from dataclasses import replace
from hashlib import sha256
import json
import unittest

from continuum.adapters import Capability, Environment, Level, Mode, check_discovery
from continuum.codex_adapter import (CodexDiscovery, FixtureAuthority, GoalState,
    read_request,resume_request,interrupt_candidate,continuation_candidate,settings_digest,quota_fixture)
from continuum.handoff import NativeContinuation,NATIVE_SIGNAL
from continuum.lifecycle import ContractError,ExecutionBinding
from continuum.portability import fingerprint


def reply(i,result):
    return json.dumps({'id':i,'result':result}).encode()


class CodexAdapterTests(unittest.TestCase):
    def setUp(self):
        self.b=ExecutionBinding('fake:codex','account','exact-thread','workspace','configuration','authority','binding',1,'grant',('read','write'),('code',))
        self.c=NativeContinuation('task',1,3,1,1,fingerprint(self.b),'a'*64,self.b.session_id,'native-history')
        self.read={'thread':{'id':self.b.session_id,'ephemeral':False,'status':{'type':'notLoaded'}}}
        self.resumed={'thread':{'id':self.b.session_id,'ephemeral':False,'status':{'type':'idle'}},
                      'model':'fixture-model','modelProvider':'fixture-provider','cwd':'/fixture',
                      'approvalPolicy':'on-request','approvalsReviewer':'user','sandbox':{'type':'workspaceWrite'},
                      'serviceTier':None,'reasoningEffort':'high'}
        self.expected=settings_digest(self.resumed)

    def candidate(self,read=None,resumed=None,**changes):
        r=reply(1,self.read if read is None else read)
        s=reply(2,self.resumed if resumed is None else resumed)
        args=dict(continuation_digest=fingerprint(self.c),read_digest=sha256(r).hexdigest(),
                  resume_digest=sha256(s).hexdigest(),account_ref=self.b.account_ref,
                  authority_fingerprint=self.b.authority_fingerprint,config_fingerprint=self.b.config_fingerprint,
                  workspace_id=self.b.workspace_id,settings_subset_digest=self.expected,
                  exclusive_idle=True,effects_settled=True,goal=GoalState.ABSENT)
        args.update(changes)
        return continuation_candidate(self.b,self.c,r,s,FixtureAuthority(**args))

    def test_exact_thread_requests_no_overrides(self):
        self.assertEqual(read_request(self.b,self.c),{'id':1,'method':'thread/read','params':{'threadId':'exact-thread','includeTurns':False}})
        self.assertEqual(resume_request(self.b,self.c),{'id':2,'method':'thread/resume','params':{'threadId':'exact-thread','excludeTurns':True}})
        self.assertEqual(self.candidate(),{'id':3,'method':'turn/start','params':{'threadId':'exact-thread','input':[{'type':'text','text':NATIVE_SIGNAL,'text_elements':[]}]}})

    def test_binding_and_signal_fences(self):
        for c in (replace(self.c,session_id='latest'),replace(self.c,ownership_epoch=2),
                  replace(self.c,binding_digest='0'*64),replace(self.c,signal='new task')):
            with self.assertRaises(ContractError): resume_request(self.b,c)
        with self.assertRaises(ContractError): read_request(replace(self.b,provider='codex'),self.c)

    def test_read_and_resume_thread_identity_and_status(self):
        for state in ('active','systemError','unknown'):
            bad={'thread':dict(self.read['thread'],status={'type':state})}
            with self.assertRaises(ContractError): self.candidate(read=bad)
        for kw in ({'id':'other'},{'ephemeral':True},{'status':{'type':'active'}},{'status':{'type':'notLoaded'}}):
            bad=dict(self.resumed,thread=dict(self.resumed['thread'],**kw))
            with self.assertRaises(ContractError): self.candidate(resumed=bad)

    def test_settings_subset_changes_block(self):
        for k,v in (('model','different'),('reasoningEffort','low'),('approvalPolicy','never'),
                    ('sandbox',{'type':'dangerFullAccess'}),('cwd','/different'),
                    ('serviceTier','fast'),('modelProvider','different'),('approvalsReviewer','other')):
            with self.subTest(k=k),self.assertRaises(ContractError): self.candidate(resumed=dict(self.resumed,**{k:v}))
        bad=dict(self.resumed); del bad['reasoningEffort']
        with self.assertRaises(ContractError): self.candidate(resumed=bad)

    def test_authority_and_receipt_binding(self):
        for k,v in (('account_ref','other'),('authority_fingerprint','other'),('config_fingerprint','other'),
                    ('workspace_id','other'),('continuation_digest','0'*64),('read_digest','0'*64'),
                    ('resume_digest','0'*64),('exclusive_idle',False),('effects_settled',False)):
            with self.subTest(k=k),self.assertRaises(ContractError): self.candidate(**{k:v})

    def test_goal_is_optional_but_never_implicitly_mutated(self):
        for goal in (GoalState.ACTIVE,GoalState.PAUSED,GoalState.UNKNOWN):
            with self.assertRaises(ContractError): self.candidate(goal=goal)
        self.assertEqual(self.candidate()['method'],'turn/start')

    def test_malformed_rpc_fails_closed(self):
        for raw in (b'{}',b'{"id":5,"id":5,"result":{}}',b'{"id":true,"result":{}}',
                    b'{"id":5,"method":"approval","result":{}}',b'{"id":5,"error":{},"result":{}}',
                    b'{"id":5,"result":{"value":NaN}}',b' '*65537,b'\xff'):
            with self.subTest(raw=raw[:40]),self.assertRaises(ContractError): quota_fixture(raw,100)

    def test_quota_diagnostic_never_promotes(self):
        report=quota_fixture(reply(5,{'rateLimits':{'primary':{'usedPercent':10,'resetsAt':200,'windowDurationMins':300}},'ordinaryUsageAllowed':True}),100)
        self.assertEqual(report['windows'][0]['remaining'],90)
        self.assertEqual((report['support'],report['coverage_complete'],report['eligible_to_resume']),('unknown',False,None))

    def test_interrupt_is_not_safe_pause(self):
        with self.assertRaises(ContractError): interrupt_candidate(self.b,'turn')
        self.assertEqual(interrupt_candidate(self.b,'turn',explicitly_requested=True),
                         {'id':4,'method':'turn/interrupt','params':{'threadId':'exact-thread','turnId':'turn'}})

    def test_discovery_conformance_never_admits_automation(self):
        for provider in ('codex','fake:codex'):
            env=Environment(provider,'fixture','host','linux','fixture-auth','app-server')
            r=check_discovery(CodexDiscovery(env,10),env,20)
            self.assertTrue(all(not a.execution_authorized for a in r.assessments))
            self.assertTrue(all(not a.declared_requirements_met for a in r.assessments if a.mode!=Mode.MANUAL))
            by={e.capability:e.level for e in r.profile.evidence}
            self.assertEqual(by[Capability.PAUSE],Level.UNKNOWN)
            self.assertEqual(by[Capability.RESUME],Level.MOCKED if env.synthetic else Level.DOCUMENTED)
        with self.assertRaises(ContractError):
            CodexDiscovery(Environment('claude-code','fixture','host','linux','auth','app-server'),10)


if __name__=='__main__': unittest.main()
