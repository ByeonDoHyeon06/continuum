import json
import tempfile
import unittest
from pathlib import Path

from experiments.live.execution_control_trial import Trial, TrialError, settings


def call(step, turn='first', thread='owned'):
    return {'threadId': thread, 'turnId': turn, 'tool': 'fixture_step',
            'namespace': None, 'callId': f'{turn}-{step}', 'arguments': {'step': step}}


class ExecutionControlFaultTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.trial = Trial(self.root)
        self.trial.thread_id = 'owned'
        self.trial.arm_turn()
        self.trial.note_started('first')
        self.trial.note_start_reply('first')

    def checkpoint(self, binding=None):
        self.trial.tool(call('A'), 10)
        self.trial.completed_item('first-A', 'dynamicToolCall', 'completed')
        self.trial.tool(call('barrier'), 11)
        self.trial.reserve_interrupt()
        self.trial.observe_terminal('first', 'interrupted')
        self.trial.resolve_barrier(11)
        self.trial.make_checkpoint(binding if binding is not None else {'test_binding': True})

    def test_complete_exact_two_turn_case(self):
        self.checkpoint()
        self.trial.verify_checkpoint({'test_binding': True})
        self.trial.arm_turn()
        self.trial.note_started('second')
        self.trial.note_start_reply('second')
        self.trial.tool(call('B', 'second'), 12)
        self.trial.completed_item('second-B', 'dynamicToolCall', 'completed')
        self.trial.observe_terminal('second', 'completed')
        self.trial.verify_artifacts(('A', 'B'))
        self.assertEqual(self.trial.report['duplicate_calls'], 0)
        with self.assertRaises(TrialError):
            self.trial.arm_turn()

    def test_early_or_foreign_call_cannot_write(self):
        for params in (call('B'), call('A', thread='foreign'), call('A', turn='stale')):
            with self.subTest(params=params), self.assertRaises(TrialError):
                self.trial.tool(params, 10)
        self.assertEqual(list(self.trial.workspace.iterdir()), [])

    def test_duplicates_and_lost_tool_response_cannot_write_twice(self):
        self.trial.tool(call('A'), 10)
        before = (self.trial.workspace / 'a.txt').stat()
        # Lose the response after the fixture committed the write.
        with self.assertRaises(TrialError):
            self.trial.tool(call('A'), 11)
        after = (self.trial.workspace / 'a.txt').stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.assertEqual(self.trial.report['duplicate_calls'], 1)

    def test_unsettled_barrier_and_interrupted_write_block_checkpoint(self):
        self.trial.tool(call('A'), 10)
        with self.assertRaises(TrialError):
            self.trial.tool(call('barrier'), 11)
        self.trial.completed_item('first-A', 'dynamicToolCall', 'completed')
        self.trial.tool(call('barrier'), 11)
        self.trial.reserve_interrupt()
        with self.assertRaises(TrialError):
            self.trial.reserve_interrupt()
        with self.assertRaises(TrialError):
            self.trial.make_checkpoint({'test_binding': True})
        self.trial.observe_terminal('first', 'interrupted')
        with self.assertRaises(TrialError):
            self.trial.make_checkpoint({'test_binding': True})
        self.trial.resolve_barrier(11)
        (self.trial.journal / 'intent-B').write_text('unresolved')
        with self.assertRaises(TrialError):
            self.trial.make_checkpoint({'test_binding': True})

    def test_lost_start_reply_cannot_be_reissued(self):
        self.checkpoint()
        self.trial.verify_checkpoint({'test_binding': True})
        self.trial.arm_turn()
        with self.assertRaises(TrialError):
            self.trial.arm_turn()

    def test_checkpoint_and_settings_drift_block_continuation(self):
        self.checkpoint()
        with self.assertRaisesRegex(TrialError, 'execution-binding-drift'):
            self.trial.verify_checkpoint({'test_binding': False})
        self.assertTrue(self.trial.report['checkpoint_payload_verified'])
        self.assertEqual(self.trial.report['changed_binding_fields'], ['test_binding'])
        (self.trial.workspace / 'a.txt').write_text('tampered')
        with self.assertRaisesRegex(TrialError, 'artifact-or-receipt-mismatch'):
            self.trial.verify_checkpoint({'test_binding': True})
        (self.trial.workspace / 'a.txt').write_bytes(b'A\n')
        path = self.trial.journal / 'checkpoint.json'
        forged = json.loads(path.read_text())
        forged['body']['original_request_sha256'] = 'forged'
        path.write_text(json.dumps(forged))
        with self.assertRaisesRegex(TrialError, 'checkpoint-digest-mismatch'):
            self.trial.verify_checkpoint({'test_binding': True})
        with self.assertRaises(TrialError):
            self.trial.arm_turn()

    def test_reduced_permissions_are_still_binding_drift(self):
        known = settings(response_binding(self.trial.workspace, sandbox={'type': 'dangerFullAccess'}),
                         {}, self.trial.workspace)
        narrower = settings(response_binding(self.trial.workspace), {}, self.trial.workspace)
        self.checkpoint(known)
        with self.assertRaisesRegex(TrialError, 'execution-binding-drift'):
            self.trial.verify_checkpoint(narrower)
        self.assertEqual(self.trial.report['changed_binding_fields'], ['sandbox'])
        with self.assertRaises(TrialError):
            self.trial.arm_turn()

    def test_timeout_closes_admission(self):
        self.trial.deadline = 0
        with self.assertRaises(TrialError):
            self.trial.tool(call('A'), 10)
        self.assertEqual(list(self.trial.workspace.iterdir()), [])

    def test_workspace_replacement_with_same_bytes_is_rejected(self):
        self.checkpoint()
        self.trial.workspace.rename(self.root / 'old-workspace')
        self.trial.workspace.mkdir()
        (self.trial.workspace / 'a.txt').write_bytes(b'A\n')
        with self.assertRaisesRegex(TrialError, 'workspace-directory-identity-mismatch'):
            self.trial.verify_checkpoint({'test_binding': True})

    def test_ambiguous_checkpoint_json_is_rejected(self):
        self.checkpoint()
        path = self.trial.journal / 'checkpoint.json'
        body = path.read_text()
        path.write_text('{"sha256":"shadowed",' + body[1:])
        with self.assertRaisesRegex(TrialError, 'checkpoint-duplicate-json-key'):
            self.trial.verify_checkpoint({'test_binding': True})


def response_binding(workspace, **overrides):
    return {
        'model': 'fixture-model', 'modelProvider': 'openai', 'reasoningEffort': None,
        'serviceTier': None, 'cwd': str(workspace), 'runtimeWorkspaceRoots': [],
        'approvalPolicy': 'never', 'approvalsReviewer': 'user',
        'sandbox': {'type': 'readOnly', 'networkAccess': False},
        'activePermissionProfile': None, 'instructionSources': [],
        **overrides,
    }


class ExecutionBindingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.hashes = {'config.toml': '1' * 64, 'environments.toml': '2' * 64}

    def binding(self, **overrides):
        return settings(response_binding(self.workspace, **overrides), self.hashes, self.workspace)

    def test_proven_path_and_profile_encodings_are_equivalent(self):
        first = self.binding(activePermissionProfile={'id': ':read-only'})
        second = self.binding(cwd=f'{self.root}//./workspace/',
                              activePermissionProfile={'extends': None, 'id': ':read-only'})
        self.assertEqual(first, second)
        self.assertEqual(first, json.loads(json.dumps(first, sort_keys=True)))

    def test_actual_settings_and_authority_remain_distinct(self):
        original = self.binding()
        for field, value in (
            ('model', 'other-model'), ('reasoningEffort', 'high'), ('reasoningEffort', 'none'),
            ('serviceTier', 'default'), ('approvalPolicy', 'onRequest'),
            ('sandbox', {'type': 'readOnly', 'networkAccess': True}),
            ('sandbox', {'type': 'dangerFullAccess'}),
            ('activePermissionProfile', {'id': ':read-only'}),
            ('runtimeWorkspaceRoots', [str(self.workspace)]),
            ('instructionSources', [str(self.workspace / 'AGENTS.md')]),
        ):
            with self.subTest(field=field, value=value):
                self.assertNotEqual(original[field], self.binding(**{field: value})[field])

    def test_cwd_and_path_list_order_are_evidence(self):
        source_a = str(self.root / 'a')
        source_b = str(self.root / 'b')
        with self.assertRaisesRegex(TrialError, 'cwd'):
            self.binding(cwd=source_a)
        for field in ('runtimeWorkspaceRoots', 'instructionSources'):
            self.assertNotEqual(self.binding(**{field: [source_a, source_b]})[field],
                                self.binding(**{field: [source_b, source_a]})[field])

    def test_missing_unknown_and_unproven_path_fields_are_rejected(self):
        for field in response_binding(self.workspace):
            payload = response_binding(self.workspace)
            del payload[field]
            with self.subTest(field=field), self.assertRaisesRegex(TrialError, field):
                settings(payload, self.hashes, self.workspace)
        for field, value in (
            ('model', 'unknown'), ('model', 'default'), ('reasoningEffort', 'unknown'), ('serviceTier', 'unknown'),
            ('sandbox', {'type': 'readOnly'}), ('runtimeWorkspaceRoots', None),
            ('instructionSources', None), ('cwd', f'{self.workspace}/../workspace'),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(TrialError, field):
                self.binding(**{field: value})

    def test_raw_config_bytes_are_bound_and_file_failures_attributed(self):
        from experiments.live.execution_control_trial import test_profile_hashes, verify_profile_unchanged

        for name in self.hashes:
            (self.root / name).write_text(f'# {name}\n')
        initial = test_profile_hashes(self.root)
        (self.root / 'environments.toml').write_text('include_local = true\n')
        changed = test_profile_hashes(self.root)
        self.assertEqual(initial['config.toml'], changed['config.toml'])
        self.assertNotEqual(initial['environments.toml'], changed['environments.toml'])
        with self.assertRaisesRegex(TrialError, 'profile-file-changed:environments.toml'):
            verify_profile_unchanged(self.root, initial)
        (self.root / 'environments.toml').unlink()
        with self.assertRaisesRegex(TrialError, 'environments.toml'):
            test_profile_hashes(self.root)
