from dataclasses import replace
from hashlib import sha256
import json
import unittest

from continuum.adapters import Capability, Environment, Level, Mode, check_discovery
from continuum.claude_adapter import (ClaudeDiscovery, FixtureAuthority, NativeState, Settings,
    Signal, hook_fixture, quota_fixture, resume_candidate)
from continuum.handoff import NativeContinuation, NATIVE_SIGNAL
from continuum.lifecycle import ContractError, ExecutionBinding
from continuum.portability import fingerprint


class ClaudeAdapterTests(unittest.TestCase):
    def setUp(self):
        self.b=ExecutionBinding('fake:claude-code','account','12345678-1234-4234-9234-123456789abc',
            'workspace','config','authority','binding',1,'grant',('read','write'),('code',))
        self.c=NativeContinuation('task',1,3,1,1,fingerprint(self.b),'a'*64,self.b.session_id,'native-history')
        self.s=Settings('/fixture','model','high','default')
        self.a=FixtureAuthority(fingerprint(self.c),fingerprint(self.b),fingerprint(self.s),
            'interactive-cli',True,True,NativeState.ABSENT)
        self.path='/fixture/private-transcript.jsonl'
        self.digest=sha256(self.path.encode()).hexdigest()

    def raw(self,**kw):
        data=dict(session_id=self.b.session_id,cwd=self.s.cwd,transcript_path=self.path)
        data.update(kw); return json.dumps(data).encode()

    def hook(self,event,**kw):
        return hook_fixture(self.raw(hook_event_name=event,**kw),self.b,self.s.cwd,self.digest)

    def quota(self,**kw):
        return quota_fixture(self.raw(**kw),self.b,self.s.cwd,100)

    def test_exact_session_argv_without_overrides(self):
        r=resume_candidate(self.b,self.c,self.s,self.a)
        self.assertEqual(r.argv,('claude','--resume',self.b.session_id,NATIVE_SIGNAL))
        self.assertEqual(r.cwd,self.s.cwd)
        self.assertFalse(r.execution_authorized)

    def test_reject_alias_fork_and_foreign_binding(self):
        for sid in ('latest','--continue',self.b.session_id.upper()):
            with self.assertRaises(ContractError): resume_candidate(replace(self.b,session_id=sid),self.c,self.s,self.a)
        for c in (replace(self.c,session_id='other'),replace(self.c,signal='new task'),
                  replace(self.c,ownership_epoch=2),replace(self.c,binding_digest='0'*64)):
            with self.assertRaises(ContractError): resume_candidate(self.b,c,self.s,self.a)

    def test_settings_and_mode_fence(self):
        for k,v in (('cwd','/else'),('model','new'),('effort','low'),('permission_mode','bypassPermissions')):
            with self.assertRaises(ContractError): resume_candidate(self.b,self.c,replace(self.s,**{k:v}),self.a)
        for kw in ({'surface':'print-sdk'},{'binding_digest':'0'*64},{'continuation_digest':'0'*64},
                   {'exclusive_idle':False},{'effects_settled':False}):
            with self.assertRaises(ContractError): resume_candidate(self.b,self.c,self.s,replace(self.a,**kw))

    def test_native_continuation_conflict(self):
        for state in (NativeState.ACTIVE,NativeState.SCHEDULED,NativeState.UNKNOWN):
            with self.assertRaises(ContractError): resume_candidate(self.b,self.c,self.s,replace(self.a,native_state=state))

    def test_statusline_fractional_quota_and_redaction(self):
        r=self.quota(rate_limits={'five_hour':{'used_percentage':23.5,'resets_at':200},
            'seven_day':{'used_percentage':75,'resets_at':500},'spend_limit':{'limit_usd':999}})
        self.assertEqual([x['remaining'] for x in r['windows']],[76.5,25])
        self.assertEqual((r['support'],r['coverage_complete'],r['eligible_to_resume']),('unknown',False,None))
        self.assertIn('additional-limits-unverified',r['issues'])
        self.assertNotIn('999',str(r)); self.assertNotIn(self.path,str(r))

    def test_missing_and_elapsed_never_replenish(self):
        self.assertEqual(self.quota()['windows'],[])
        r=self.quota(rate_limits={'five_hour':{'used_percentage':100,'resets_at':99}})
        self.assertEqual(r['windows'][0]['remaining'],0)
        self.assertIn('five_hour-reset-elapsed',r['issues'])
        self.assertIn('seven_day-absent',r['issues'])

    def test_malformed_quota_and_bounded_input(self):
        for v in (-1,101,True,'50',float('inf')):
            with self.assertRaises(ContractError): self.quota(rate_limits={'five_hour':{'used_percentage':v}})
        for raw in (b'{}',b'{"x":1,"x":2}',b' '*65537,b'\xff'):
            with self.assertRaises(ContractError): quota_fixture(raw,self.b,self.s.cwd,100)

    def test_session_and_tool_hook_signals_not_receipts(self):
        self.assertEqual(self.hook('SessionStart',source='resume').signal,Signal.SESSION_RESUMED)
        for event,signal in (('PreToolUse',Signal.TOOL_STARTED),('PostToolUse',Signal.TOOL_REPORTED),
                             ('PostToolUseFailure',Signal.TOOL_UNCERTAIN)):
            r=self.hook(event,tool_use_id='tool-1',tool_input={'secret':'never-export'})
            self.assertEqual(r.signal,signal)
            self.assertEqual(r.operation_digest,sha256(b'tool-1').hexdigest())
            self.assertFalse(r.quiescence_verified); self.assertFalse(r.completion_verified)
            self.assertNotIn('never-export',repr(r))

    def test_stop_is_not_completion_or_quiescence(self):
        r=self.hook('Stop',stop_hook_active=False,background_tasks=[],session_crons=[])
        self.assertEqual(r.signal,Signal.TURN_ENDED)
        self.assertFalse(r.completion_verified); self.assertFalse(r.quiescence_verified)
        self.assertEqual(self.hook('Stop',stop_hook_active=False).signal,Signal.BOUNDARY_UNKNOWN)
        for kw in ({'stop_hook_active':True},{'background_tasks':[{}]},{'session_crons':[{}]}):
            args=dict(stop_hook_active=False,background_tasks=[],session_crons=[]); args.update(kw)
            self.assertEqual(self.hook('Stop',**args).signal,Signal.NATIVE_CONFLICT)

    def test_stop_failure_distinguishes_rate_limit(self):
        for error,signal in (('rate_limit',Signal.EXHAUSTED),('authentication_failed',Signal.FAILURE),
                             ('server_error',Signal.FAILURE)):
            r=self.hook('StopFailure',error=error,error_details='private')
            self.assertEqual(r.signal,signal); self.assertFalse(r.quiescence_verified)

    def test_foreign_and_unsupported_hook(self):
        for kw in ({'session_id':'other'},{'cwd':'/else'},{'transcript_path':'/other'}):
            with self.assertRaises(ContractError): self.hook('SessionStart',source='resume',**kw)
        with self.assertRaises(ContractError): self.hook('SessionStart',source='startup')
        with self.assertRaises(ContractError): self.hook('unknown')
        with self.assertRaises(ContractError): self.hook('Stop',stop_hook_active=False,background_tasks='bad')

    def test_discovery_conformance(self):
        for provider in ('claude-code','fake:claude-code'):
            env=Environment(provider,'fixture','host','linux','fixture-auth','cli')
            report=check_discovery(ClaudeDiscovery(env,10),env,20)
            self.assertTrue(all(not a.execution_authorized for a in report.assessments))
            self.assertTrue(all(not a.declared_requirements_met for a in report.assessments if a.mode!=Mode.MANUAL))
            by={e.capability:e.level for e in report.profile.evidence}
            self.assertEqual(by[Capability.PAUSE],Level.UNKNOWN)
            self.assertEqual(by[Capability.NATIVE_COORDINATION],Level.UNKNOWN)
            self.assertEqual(by[Capability.OBSERVATION],Level.MOCKED if env.synthetic else Level.DOCUMENTED)


if __name__=='__main__': unittest.main()
