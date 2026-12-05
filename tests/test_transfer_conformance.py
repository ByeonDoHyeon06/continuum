"""M5.3a: offline-only direction-specific transfer conformance.

Captured workspace review and synthetic durable ownership are separate paths:
the captured-checkpoint transfer guard must remain closed.
"""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile
import unittest

from continuum.adapters import Environment, Mode, check_discovery
from continuum.capture import verify_workspace
from continuum.codec import encode
from continuum.claude_adapter import ClaudeDiscovery
from continuum.codex_adapter import CodexDiscovery
from continuum.drain import BoundaryEvent, DrainEpisode, Signal
from continuum.handoff import preview_transfer, verify_reviewed
from continuum.lifecycle import Action, ContractError, Event, ExecutionBinding, RequestContract, State
from continuum.portability import CriterionEvidence, TransferIntent, fingerprint
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore


class TransferConformanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'repo'
        self.root.mkdir()
        self.file = self.root / 'work.txt'
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.file.write_bytes(b'base\n')
        self.git('add', 'work.txt')
        self.git('commit', '-qm', 'base')
        self.file.write_bytes(b'staged\n')
        self.git('add', 'work.txt')
        self.file.write_bytes(b'unstaged\n')
        self.path = Path(tmp.name) / 'state.db'
        self.store = OfflineTaskStore(self.path)
        self.addCleanup(lambda: self.store.close())
        self.ctl = SimulationController(self.store)
        self.source = FakeProvider('fake:codex')
        self.target = FakeProvider('fake:claude-code')
        self.request = 'Finish the original work.'
        self.scope = 'Only change work.txt.'
        classes = ('code', 'request', 'scope')
        self.contract = RequestContract('task', 1, 'request', 'scope', ('bytes', 'review'),
            100, 4, True, sha256(self.request.encode()).hexdigest(),
            sha256(self.scope.encode()).hexdigest(), 'workspace', 'initial-grant',
            ('read', 'write'), classes)
        self.src = ExecutionBinding(self.source.name, 'source-account', 'source-thread',
            'workspace', 'source-config', 'source-authority', 'source-binding', 1,
            'initial-grant', ('read', 'write'), classes)
        self.dst = ExecutionBinding(self.target.name, 'destination-account',
            '12345678-1234-4234-8234-123456789abc', 'workspace', 'destination-config',
            'destination-authority', 'destination-binding', 2, 'transfer-grant',
            ('read',), classes)
        self.running = self.ctl.start(self.source,
            self.ctl.activate(self.source, self.contract, self.src, 0, explicit_opt_in=True), 1)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args],
                                       stderr=subprocess.DEVNULL)

    def reopen(self):
        self.store.close()
        self.store = OfflineTaskStore(self.path, existing_only=True)
        self.ctl = SimulationController(self.store)

    def wait(self, captured=False):
        t = self.ctl.drain(self.source, self.running, 2).task
        if not captured:
            return self.ctl.checkpoint(self.source, t, 5, due_at=10,
                                       data_classes=self.contract.data_classes).task
        episode = DrainEpisode(t, at=2, deadline=20, operations=(),
                               inventory_complete=True, inventory_receipt='fixture-inventory')
        episode.accept(BoundaryEvent(episode.fence, 1, 3, Signal.QUIESCENT,
                                    'fixture-boundary'), now=3)
        return episode.capture(self.ctl, self.source, t, 5, root=self.root,
            allowed_paths=('work.txt',), due_at=10, native_history_ref='private-history',
            progress_ref='progress', next_action_ref='next',
            criteria=tuple(CriterionEvidence(c, 'unknown') for c in self.contract.criteria),
            data_classes=self.contract.data_classes, explicitly_authorized=True)

    def intent(self, t):
        return TransferIntent('transfer', 'task', 1, self.src.binding_id, 1,
            t.revision, t.attempt, t.checkpoint_digest, self.dst.provider,
            self.dst.account_ref, self.dst.workspace_id, self.dst.config_fingerprint,
            self.dst.authority_fingerprint, self.dst.authority_ref,
            self.dst.allowed_actions, self.dst.data_classes, 80)

    def prepare(self, t, intent=None, approval=True):
        return self.ctl.prepare_transfer(self.source, self.target, t, intent or self.intent(t),
                                         6, explicit_approval=approval)

    def bind(self, t, dst=None, quota=True):
        return self.ctl.bind_destination(self.target, t, dst or self.dst, 7, quota_ready=quota)

    def snapshot(self):
        return (self.store.get('task', 1), self.store.history('task', 1),
                self.store.pending_wake('task', 1))

    def stale_event(self, t, action):
        return Event(task_id='task', generation=1, revision=t.revision, attempt=t.attempt,
            action=action, at=t.updated_at+1, binding=self.src, binding_id=self.src.binding_id,
            ownership_epoch=1)

    def test_discovery_does_not_grant_transfer_or_resume(self):
        a = Environment('fake:codex', 'fixture', 'same-host', 'linux', 'fixture', 'app-server')
        b = Environment('fake:claude-code', 'fixture', 'same-host', 'linux', 'fixture', 'cli')
        for adapter, env in ((CodexDiscovery(a, 1), a), (ClaudeDiscovery(b, 1), b)):
            report = check_discovery(adapter, env, 2)
            self.assertTrue(all(not x.execution_authorized for x in report.assessments))
            self.assertTrue(all(not x.declared_requirements_met for x in report.assessments
                                if x.mode != Mode.MANUAL))
            with self.assertRaises(ContractError):
                check_discovery(adapter, replace(env, host_ref='other-host'), 2)

    def test_captured_review_preserves_exact_request_and_dirty_bytes(self):
        t = self.wait(captured=True)
        self.reopen()
        before = self.snapshot()
        evidence = self.store.capture_evidence('task', 1)
        i = self.intent(t)
        packet = preview_transfer(t, evidence, i, 6, request=self.request, scope=self.scope)
        self.assertTrue(verify_reviewed(packet, t, evidence, i, 6, reviewed_digest=fingerprint(packet)))
        self.assertTrue(verify_workspace(evidence, self.root, explicitly_authorized=True))
        self.assertEqual((packet.request, packet.scope), (self.request, self.scope))
        self.assertEqual(tuple(c.criterion for c in packet.criteria), self.contract.criteria)
        self.assertEqual(self.git('show', ':work.txt'), b'staged\n')
        self.assertEqual(self.file.read_bytes(), b'unstaged\n')
        self.assertNotIn('private-history', encode(packet))
        # Even a reviewed packet and matching workspace cannot open the live gate.
        with self.assertRaisesRegex(ContractError, 'captured transfer requires'):
            self.prepare(t, i)
        self.assertEqual(self.snapshot(), before)

    def test_captured_workspace_drift_and_review_tampering(self):
        t = self.wait(captured=True)
        evidence = self.store.capture_evidence('task', 1)
        i = self.intent(t)
        packet = preview_transfer(t, evidence, i, 6, request=self.request, scope=self.scope)
        before = self.snapshot()
        for modified in (replace(packet, request='different objective'),
                         replace(packet, criteria=packet.criteria[:1])):
            with self.assertRaises(ContractError):
                verify_reviewed(modified, t, evidence, i, 6, reviewed_digest=fingerprint(packet))
        self.file.write_bytes(b'tampered\n')
        with self.assertRaises(ContractError):
            verify_workspace(evidence, self.root, explicitly_authorized=True)
        self.file.write_bytes(b'unstaged\n')
        self.git('add', 'work.txt')
        with self.assertRaises(ContractError):
            verify_workspace(evidence, self.root, explicitly_authorized=True)
        self.assertEqual(self.snapshot(), before)

    def test_no_implicit_transfer_or_expanded_authority(self):
        t = self.wait()
        before = self.snapshot()
        with self.assertRaises(ContractError):
            self.prepare(t, approval=False)
        for change in ({'approval_ref': self.src.authority_ref},
                       {'destination_provider': 'fake:gemini'},
                       {'destination_workspace_id': 'other-workspace'},
                       {'allowed_actions': ('delete',)}, {'data_classes': ('secret',)},
                       {'expires_at': 6}):
            with self.subTest(change=change), self.assertRaises(ContractError):
                self.prepare(t, replace(self.intent(t), **change))
        self.assertEqual(self.snapshot(), before)

    def test_source_still_running_rejects_transfer(self):
        t = self.wait()
        i = self.intent(t)
        active = self.ctl.begin_resume(self.source, t, 10, quota_ready=True).task
        active = self.ctl.launched(self.source, active, 11)
        before = self.snapshot()
        with self.assertRaises(ContractError):
            self.ctl.prepare_transfer(self.source, self.target, active, i, 12,
                                      explicit_approval=True)
        self.assertEqual(self.snapshot(), before)

    def test_durable_mock_transfer_and_source_fence(self):
        t = self.wait()
        p = self.prepare(t)
        self.reopen()
        self.assertEqual(self.store.get('task', 1), p)
        self.assertEqual((p.state, p.binding, p.ownership_epoch, p.attempt),
                         (State.TRANSFERRING, None, 2, t.attempt))
        self.assertIsNone(self.store.pending_wake('task', 1))
        with self.assertRaises(ContractError):
            self.prepare(t)
        d = self.bind(p)
        self.reopen()
        self.assertEqual(self.store.get('task', 1), d)
        self.assertEqual((d.contract, d.binding, d.attempt, d.ownership_epoch),
                         (t.contract, self.dst, t.attempt+1, 2))
        with self.assertRaises(ContractError):
            self.bind(p)
        for action in (Action.WAKE, Action.LAUNCHED, Action.COMPLETE):
            with self.assertRaises(ContractError):
                self.store.apply(self.stale_event(d, action))
        running = self.ctl.launched(self.target, d, 8)
        with self.assertRaises(ContractError):
            self.ctl.complete(self.target, running, 9, passed_criteria=('bytes',))
        done = self.ctl.complete(self.target, running, 9, passed_criteria=self.contract.criteria)
        self.assertEqual(done.state, State.COMPLETED)
        self.assertEqual([x['kind'] for x in self.store.history('task', 1)].count('bind'), 1)

    def test_destination_mismatch_and_unknown_quota_do_not_consume_intent(self):
        p = self.prepare(self.wait())
        before = self.snapshot()
        for change in ({'account_ref': 'different'}, {'config_fingerprint': 'changed'},
                       {'authority_fingerprint': 'changed'}, {'ownership_epoch': 3},
                       {'allowed_actions': ('read', 'write')}):
            with self.subTest(change=change), self.assertRaises(ContractError):
                self.bind(p, replace(self.dst, **change))
        for quota in (False, None):
            with self.assertRaises(ContractError):
                self.bind(p, quota=quota)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.bind(p).binding, self.dst)

    def test_cancel_after_prepare_survives_restart(self):
        p = self.prepare(self.wait())
        stopped = self.ctl.stop(p, 7, action=Action.CANCEL)
        self.reopen()
        self.assertEqual(self.store.get('task', 1), stopped)
        self.assertEqual(stopped.state, State.CANCELED)
        with self.assertRaises(ContractError):
            self.bind(p)
        self.assertIsNone(self.store.pending_wake('task', 1))

    def test_ambiguous_mock_destination_blocks_without_retry(self):
        p = self.prepare(self.wait())
        d = self.bind(p)
        # A bound candidate is not proof of launch. Model unresolved outcome
        # as explicit BLOCK, never as a retry or implicit source rollback.
        self.reopen()
        blocked = self.ctl.stop(d, 8, action=Action.BLOCK)
        self.reopen()
        self.assertEqual(self.store.get('task', 1), blocked)
        self.assertEqual(blocked.state, State.BLOCKED)
        with self.assertRaises(ContractError):
            self.bind(p)
        with self.assertRaises(ContractError):
            self.ctl.launched(self.target, d, 9)
        self.assertIsNone(self.store.pending_wake('task', 1))


if __name__ == '__main__':
    unittest.main()
