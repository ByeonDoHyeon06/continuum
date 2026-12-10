from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from continuum.lease import LaunchReceipt, LeaseCoordinator
from continuum.lifecycle import Action, ContractError, State
from continuum.reconciliation import HostObservation, HostState, history_digest
from continuum.portability import fingerprint
from continuum.scheduler import PullScheduler
from continuum.store import OfflineTaskStore
from experiments.live.controller_restart_live import (
    KEY, event, register_trial, verified_pause,
)

class LiveControllerRestartTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        subprocess.run(['git', 'init', '-q', '-b', 'main', str(self.root)], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Fixture', '-c',
                        'user.email=fixture@example.invalid', 'commit', '--allow-empty', '-qm', 'empty'],
                       check=True)
        self.root.joinpath('.git').chmod(0o700)
        self.path = self.root / '.git' / 'trial.db'
        with closing(OfflineTaskStore(self.path)) as store:
            task = register_trial(store, self.root, 'fixture-thread', 'a'*64, 'b'*64, 1, 170)
            task = store.apply(event(task, Action.START, 2))
            task = store.apply(event(task, Action.DRAIN, 3))
            (self.root / "a.txt").write_bytes(b"A\n")
            self.task = verified_pause(store, task, self.root, at=4, stopped_at=5,
                                       history_ref='history:fixture', operation_digest=sha256(b'A\n').hexdigest(),
                                       terminal_digest='d'*64)

    def test_trial_wake_uses_durable_lease_without_quota_bit(self):
        with closing(OfflineTaskStore(self.path, existing_only=True)) as store:
            current = store.get(*KEY)
            self.assertEqual(current, self.task)
            self.assertFalse(PullScheduler(store).snapshot(6).due)
            ticket = PullScheduler(store, restart_trial=True).snapshot(6).due[0]
            leases = LeaseCoordinator(store, restart_trial=True)
            lease = leases.claim(ticket, 6)
            self.assertIsNone(leases.claim(ticket, 6))
            evidence = store.capture_evidence(*KEY)
            observation = HostObservation(fingerprint(current), fingerprint(current.binding),
                history_digest(evidence), 6, HostState.IDLE, True, True, 'c'*64)
            with self.assertRaises(ContractError):
                leases.issue(lease, 6, observation=observation, root=self.root,
                             explicitly_authorized=True, quota_ready=True)
            with self.assertRaises(ContractError):
                store.apply(event(current, Action.TRIAL_WAKE, 6, wake_ref=current.wake_ref))
            issued = leases.issue_trial(lease, 6, observation=observation, root=self.root)
            self.assertIsNotNone(issued.candidate)
            self.assertFalse(PullScheduler(store, restart_trial=True).snapshot(6).due)
            data = json.loads(store.history(*KEY)[-1]['payload'])
            self.assertFalse(data['event']['quota_ready'])
            self.assertEqual(data['event']['action'], 'trial_wake')
            self.assertEqual(leases.resolve(leases.current(*KEY), 7).task.state.value, 'blocked')
            self.assertIsNone(leases.current(*KEY))

    def test_changed_workspace_prevents_trial_issue(self):
        (self.root/'a.txt').write_text('changed')
        with closing(OfflineTaskStore(self.path, existing_only=True)) as store:
            ticket = PullScheduler(store, restart_trial=True).snapshot(6).due[0]
            leases = LeaseCoordinator(store, restart_trial=True)
            lease = leases.claim(ticket,6)
            evidence = store.capture_evidence(*KEY)
            observation = HostObservation(fingerprint(self.task), fingerprint(self.task.binding),
                history_digest(evidence), 6, HostState.IDLE, True, True,'c'*64)
            result = leases.issue_trial(lease, 6, observation=observation, root=self.root)
            self.assertIsNone(result.candidate)
            self.assertEqual(result.reason, 'workspace-unverified')

    def test_matching_launch_receipt_is_required_to_retire_issued_lease(self):
        with closing(OfflineTaskStore(self.path, existing_only=True)) as store:
            leases = LeaseCoordinator(store, restart_trial=True)
            ticket, = PullScheduler(store, restart_trial=True).snapshot(6).due
            lease = leases.claim(ticket, 6)
            capture = store.capture_evidence(*KEY)
            observation = HostObservation(fingerprint(self.task), fingerprint(self.task.binding),
                                          history_digest(capture), 6, HostState.IDLE, True, True, 'c'*64)
            issued = leases.issue_trial(lease, 6, observation=observation, root=self.root)
            active = leases.current(*KEY)
            self.assertEqual(active.command_digest, fingerprint(issued.candidate))
            started = HostObservation(fingerprint(issued.task), fingerprint(self.task.binding),
                                       history_digest(capture), 7, HostState.ACTIVE, True, True, 'c'*64, 'd'*64)
            with self.assertRaises(ContractError):
                leases.resolve(active, 7, receipt=LaunchReceipt('e'*64, started), root=self.root,
                               explicitly_authorized=True)
            result = leases.resolve(active, 7, receipt=LaunchReceipt(active.command_digest, started),
                                    root=self.root, explicitly_authorized=True)
            self.assertEqual(result.task.state, State.RUNNING)
            self.assertEqual(result.task.attempt, 2)
            self.assertIsNone(store.pending_wake(*KEY))
            self.assertIsNone(leases.current(*KEY))
            with self.assertRaises(ContractError):
                leases.resolve(active, 8)
