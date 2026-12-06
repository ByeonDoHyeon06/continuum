import json
import tempfile
import unittest
from pathlib import Path

from experiments.live.execution_control_trial import Trial, TrialError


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

    def checkpoint(self):
        self.trial.tool(call('A'), 10)
        self.trial.completed_item('first-A', 'dynamicToolCall', 'completed')
        self.trial.tool(call('barrier'), 11)
        self.trial.reserve_interrupt()
        self.trial.observe_terminal('first', 'interrupted')
        self.trial.resolve_barrier(11)
        self.trial.make_checkpoint({'test_binding': True})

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

    def test_timeout_closes_admission(self):
        self.trial.deadline = 0
        with self.assertRaises(TrialError):
            self.trial.tool(call('A'), 10)
        self.assertEqual(list(self.trial.workspace.iterdir()), [])
