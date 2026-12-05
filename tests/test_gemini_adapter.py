from dataclasses import replace
from hashlib import sha256
import json
import unittest

from continuum.adapters import Capability, Environment, Level, Mode, check_discovery
from continuum.gemini_adapter import (GeminiDiscovery, FixtureAuthority, Settings,
    Signal, hook_fixture, quota_diagnostic, resume_candidate, MAX_BYTES)
from continuum.handoff import NativeContinuation, NATIVE_SIGNAL
from continuum.lifecycle import ContractError, ExecutionBinding
from continuum.portability import fingerprint


class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.b = ExecutionBinding('fake:gemini-cli', 'account',
            '12345678-1234-4234-8234-123456789abc', 'ws', 'config', 'authority',
            'b', 1, 'grant', ('read',), ('code',))
        self.n = NativeContinuation('task', 1, 3, 1, 1, fingerprint(self.b),
            'a'*64, self.b.session_id, 'history')
        self.s = Settings('/workspace', 'model', 'default', 'b'*64)
        self.a = FixtureAuthority(fingerprint(self.n), fingerprint(self.b),
                                  fingerprint(self.s), True, True, True)
        self.data = dict(session_id=self.b.session_id, cwd=self.s.cwd,
            transcript_path='/private/history.json', timestamp='2026-12-05T10:00:00Z',
            hook_event_name='SessionStart', source='resume')
        self.digest = sha256(self.data['transcript_path'].encode()).hexdigest()

    def hook(self, **kw):
        return hook_fixture(json.dumps(self.data | kw).encode(), self.b,
                            self.s.cwd, self.digest)

    def test_discovery(self):
        for provider in ('gemini-cli', 'fake:gemini-cli'):
            e = Environment(provider, 'fixture', 'host', 'linux', 'auth', 'cli')
            report = check_discovery(GeminiDiscovery(e, 1), e, 2)
            self.assertTrue(all(not a.execution_authorized for a in report.assessments))
            self.assertTrue(all(not a.declared_requirements_met for a in report.assessments
                                if a.mode != Mode.MANUAL))
            self.assertEqual(next(x.level for x in report.profile.evidence
                                  if x.capability == Capability.PAUSE), Level.UNKNOWN)

    def test_exact_candidate(self):
        result = resume_candidate(self.b, self.n, self.s, self.a)
        self.assertEqual(result.argv, ('gemini', '--resume', self.b.session_id))
        self.assertEqual(result.cwd, self.s.cwd)
        self.assertFalse(result.execution_authorized)

    def test_reject_alias_and_live_binding(self):
        for b in (replace(self.b, session_id='latest'), replace(self.b, session_id='1'),
                  replace(self.b, provider='gemini-cli')):
            with self.assertRaises(ContractError):
                resume_candidate(b, self.n, self.s, self.a)

    def test_reject_modified_continuation(self):
        for changes in ({'revision': 4}, {'signal': 'new goal'}, {'ownership_epoch': 2},
                        {'schema_version': True}, {'session_id': 'latest'}):
            with self.assertRaises(ContractError):
                resume_candidate(self.b, replace(self.n, **changes), self.s, self.a)

    def test_settings_and_native_fences(self):
        for changes in ({'model': 'other'}, {'approval_mode': 'yolo'},
                        {'effective_config_digest': 'c'*64}, {'cwd': '/other'}):
            with self.assertRaises(ContractError):
                resume_candidate(self.b, self.n, replace(self.s, **changes), self.a)
        for field in ('exclusive_idle', 'effects_settled', 'native_retry_absent'):
            with self.assertRaises(ContractError):
                resume_candidate(self.b, self.n, self.s, replace(self.a, **{field: False}))

    def test_advisory_hooks(self):
        for kw, expected in (({}, Signal.SESSION_RESUMED),
                ({'hook_event_name':'SessionEnd','reason':'exit'}, Signal.SESSION_ENDED),
                ({'hook_event_name':'BeforeTool','tool_name':'write','tool_input':{}}, Signal.TOOL_STARTED),
                ({'hook_event_name':'AfterTool','tool_name':'write','tool_input':{},
                  'tool_response':{'private':'secret'}}, Signal.TOOL_REPORTED),
                ({'hook_event_name':'AfterAgent','stop_hook_active':False}, Signal.TURN_REPORTED),
                ({'hook_event_name':'AfterAgent','stop_hook_active':True}, Signal.RETRY_ACTIVE)):
            report = self.hook(**kw)
            self.assertEqual(report.signal, expected)
            self.assertFalse(report.quiescence_verified)
            self.assertFalse(report.completion_verified)
            self.assertNotIn('secret', repr(report))

    def test_foreign_and_malformed_hooks(self):
        for kw in ({'session_id':'latest'}, {'cwd':'/other'}, {'transcript_path':'/other'},
                   {'timestamp':'invalid'}, {'timestamp':'2026-12-05T10:00:00'},
                   {'source':'startup'}, {'hook_event_name':'AfterAgent','stop_hook_active':1},
                   {'hook_event_name':'BeforeTool','tool_name':'write','tool_input':[]},
                   {'hook_event_name':'AfterModel'}):
            with self.subTest(kw=kw), self.assertRaises(ContractError):
                self.hook(**kw)

    def test_parser_bounds(self):
        for raw in (b'', b' '* (MAX_BYTES+1), b'{"a":1,"a":2}', b'{"a":NaN}', b'[]', b'\xff'):
            with self.assertRaises(ContractError):
                hook_fixture(raw, self.b, self.s.cwd, self.digest)

    def test_quota_fails_closed(self):
        q = quota_diagnostic()
        self.assertIsNone(q['eligible_to_resume'])
        self.assertFalse(q['coverage_complete'])
        self.assertEqual(q['windows'], [])


if __name__ == '__main__':
    unittest.main()
