"""Offline user-timer projection over the existing scheduler and lease."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import AsyncMock, patch

from continuum.lifecycle import Action
from continuum.scheduler import PullScheduler
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import ClockStamp, SystemdWake, unit_id
import test_reconciliation


def stamp(now, elapsed=None, boot='a' * 32):
    return ClockStamp(boot, now * 10**9, (now if elapsed is None else elapsed) * 10**9)


class SystemdWakeTests(unittest.TestCase):
    setUp = test_reconciliation.ReconciliationTests.setUp
    git = test_reconciliation.ReconciliationTests.git
    dirty = test_reconciliation.ReconciliationTests.dirty
    episode = test_reconciliation.ReconciliationTests.episode
    capture = test_reconciliation.ReconciliationTests.capture
    waiting = test_reconciliation.ReconciliationTests.waiting

    def test_persistent_projection_reconstructs_and_clears_on_cancellation(self):
        task = self.waiting()
        with closing(OfflineTaskStore(self.path, existing_only=True)) as reopened:
            adapter = SystemdWake(reopened)
            ticket, = adapter.scheduler.snapshot(90).future
            units = adapter.units(stamp(90), self.path, Path('/usr/bin/python3'), Path('/tmp/a repo'))
            service, timer = units
            self.assertIn('Persistent=true', timer.content)
            self.assertIn('1970-01-01 00:01:40 UTC', timer.content)
            self.assertIn(unit_id(ticket), service.content)
            self.assertEqual([u.name for u in units], [u.name for u in adapter.units(
                stamp(91, boot='b' * 32), self.path, Path('/usr/bin/python3'), Path('/tmp/a repo'),
            )])
        self.ctl.stop(task, 93, action=Action.CANCEL)
        adapter = SystemdWake(self.store)
        self.assertEqual(adapter.scheduler.snapshot(100).tickets, ())
        self.assertEqual(adapter.claim(unit_id(ticket), stamp(90), stamp(100)), 'wake-unavailable')

    def test_clock_witness_and_due_time_precede_one_short_claim(self):
        self.waiting()
        adapter = SystemdWake(self.store)
        token = unit_id(adapter.scheduler.snapshot(90).future[0])
        projected = stamp(90)
        self.assertEqual(adapter.claim(token, projected, stamp(99)), 'wake-unavailable')
        self.assertEqual(adapter.claim(token, projected, stamp(100, elapsed=99)), 'wake-not-yet-due')
        self.assertEqual(adapter.claim(token, projected, stamp(105, boot='b' * 32)), 'clock-revalidation-required')
        self.assertEqual(adapter.claim(token, projected, stamp(101, elapsed=91)), 'clock-revalidation-required')
        self.assertEqual(adapter.claim(token, projected, stamp(89, elapsed=100)), 'clock-revalidation-required')
        with closing(OfflineTaskStore(self.path, existing_only=True)) as another:
            self.assertEqual(SystemdWake(another).claim(token, projected, stamp(100)), 'synthetic-lease-claimed')
        self.assertEqual(adapter.claim(token, projected, stamp(100)), 'wake-already-claimed')
        self.assertEqual(adapter.claim(token, projected, stamp(140)), 'wake-already-claimed')
        self.assertEqual(adapter.claim(token, projected, stamp(200)), 'wake-unavailable')

    def test_managed_probe_may_not_be_stolen_by_timer_callback(self):
        from continuum.quota_recheck import QuotaCoordinator
        from test_quota_recheck import QuotaRecheckTests
        task = self.waiting()
        adapter = SystemdWake(self.store)
        ticket, = adapter.scheduler.snapshot(100).due
        quota = QuotaCoordinator(self.store)
        policy = QuotaRecheckTests.policy(self, task)
        pending = quota.begin(ticket, policy, 100)
        self.assertEqual(adapter.claim(unit_id(ticket), stamp(90), stamp(101)), 'managed-probe')
        self.assertEqual(quota.current('task', 1).pending, pending)

    def test_unknown_observation_leaves_wake_read_only(self):
        from continuum.lifecycle import State, Support
        from continuum.quota_recheck import QuotaCoordinator
        from test_quota_recheck import QuotaRecheckTests

        task = self.waiting()
        adapter = SystemdWake(self.store)
        ticket, = adapter.scheduler.snapshot(100).due
        quota = QuotaCoordinator(self.store)
        policy = QuotaRecheckTests.policy(self, task)
        pending = quota.begin(ticket, policy, 100)
        unknown = QuotaRecheckTests.sample(self, policy, 100, support=Support.UNKNOWN, complete=False)
        candidate = quota.resolve(pending, 100, snapshot=unknown)
        self.assertIsNone(candidate.candidate)
        self.assertEqual(candidate.task.state, State.WAITING)
        self.assertIsNone(adapter.leases.current('task', 1))
        self.assertEqual(adapter.claim(unit_id(ticket), stamp(90), stamp(110)), 'wake-unavailable')


    def test_two_independent_callback_processes_compete_for_same_wake(self):
        self.waiting()
        token = unit_id(PullScheduler(self.store).snapshot(100).due[0])
        reply = """
from unittest.mock import patch
from continuum.systemd_wake import ClockStamp, main
with patch.object(ClockStamp, 'read', return_value=ClockStamp('a' * 32, 100 * 10**9, 100 * 10**9)):
    raise SystemExit(main())
"""
        args = [sys.executable, '-c', reply, '--db', str(self.path), 'callback',
                token, 'a' * 32, str(90 * 10**9), str(90 * 10**9)]
        first = subprocess.Popen(args, stdout=subprocess.PIPE, text=True)
        second = subprocess.Popen(args, stdout=subprocess.PIPE, text=True)
        results = []
        for process in (first, second):
            try:
                output, _ = process.communicate(timeout=5)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
            self.assertEqual(process.returncode, 0)
            results.append(json.loads(output)['result'])
        self.assertCountEqual(results, ['synthetic-lease-claimed', 'wake-already-claimed'])

    def test_scheduled_read_updates_shadow_once_with_no_execution(self):
        import json
        from continuum.lifecycle import Action
        from continuum.quota_observer import ShadowObserver
        from experiments.live.scheduled_quota_fixture import refresh_once
        from test_codex_quota_shadow import result

        task = self.waiting()
        token = unit_id(PullScheduler(self.store).snapshot(90).future[0])
        shadow = self.path.with_name('shadow.db')
        reply = self.path.with_name('quota-fixture.json')
        with closing(ShadowObserver(shadow)) as observer:
            observer.bind('native-id', 'model', 'session', 90)
            self.assertTrue(observer.matches_labels('model', 'session', 90))
            self.assertFalse(observer.matches_labels('different-model', 'session', 90))
        reply.write_text(json.dumps({'id': 5, 'result': result()}))
        self.assertEqual(refresh_once(self.path, shadow, token, stamp(90), stamp(99), reply), 'wake-unavailable')
        self.assertEqual(refresh_once(self.path, shadow, token, stamp(90), stamp(100), reply), 'shadow-observed')
        reply.unlink()
        self.assertEqual(refresh_once(self.path, shadow, token, stamp(90), stamp(100), reply), 'wake-already-claimed')
        self.assertEqual(refresh_once(self.path, shadow, token, stamp(90), stamp(200), reply), 'wake-unavailable')
        self.ctl.stop(task, 101, action=Action.CANCEL)
        self.assertEqual(refresh_once(self.path, shadow, token, stamp(90), stamp(101), reply), 'wake-unavailable')
        with closing(ShadowObserver(shadow)) as observer:
            view = observer.view(101)
            self.assertEqual([w['duration_minutes'] for w in view['windows']], [300, 10080])
            self.assertIsNone(view['eligible_to_resume'])

    def test_scheduled_trial_callback_observes_once_and_duplicate_never_opens_reader(self):
        from continuum.quota_observer import ShadowObserver
        from experiments.live import scheduled_quota_trial

        self.waiting()
        token = unit_id(PullScheduler(self.store).snapshot(90).future[0])
        root = self.path.parent
        import sqlite3
        with closing(sqlite3.connect(root / 'tasks.db')) as copy:
            self.store.db.backup(copy)
        (root / 'tasks.db').chmod(0o600)
        shadow = root / 'scheduled-shadow.db'
        (root / 'reader.json').write_text(json.dumps([str(shadow), 'unused', 'unused', 'model', 'session']))
        with closing(ShadowObserver(shadow)):
            pass

        async def read_once(options, observer, binary, auth, deadline, row):
            self.assertTrue(options.require_existing_scope)
            self.assertEqual(options.reads, 1)
            row['quota_rpc_attempts'] += 1

        with (patch.object(ClockStamp, 'read', return_value=stamp(100)),
              patch.object(scheduled_quota_trial, 'time_ns', return_value=100 * 10**9),
              patch.object(scheduled_quota_trial, 'observe', new=AsyncMock(side_effect=read_once)) as reader):
            self.assertEqual(scheduled_quota_trial.callback(root, token, stamp(90)), 0)
            # A duplicate must stop before even opening reader configuration.
            (root / 'reader.json').unlink()
            self.assertEqual(scheduled_quota_trial.callback(root, token, stamp(90)), 0)
            self.assertEqual(reader.await_count, 1)
        audit = [json.loads(line) for line in (root / 'callbacks.jsonl').read_text().splitlines()]
        self.assertEqual([(row['result'], row['quota_rpc_attempts']) for row in audit],
                         [('shadow-observed', 1), ('wake-already-claimed', 0)])

    def test_scheduled_advisory_uses_sealed_binary_under_service_path_once(self):
        from continuum.codec import canonical
        from continuum.store import _hash
        from experiments.live import scheduled_advisory_trial as scheduled

        root = self.path.parent / 'advisory-fixture'
        root.mkdir(mode=0o700)
        auth = root / 'auth-fixture'
        auth.touch()
        binary = Path(sys.executable).resolve()
        plan = {'account': 'fixture-account', 'credential': scheduled.authority_ref(auth), 'due': 100,
                'binary': str(binary), 'binary_identity': scheduled.authority_ref(binary), 'auth': str(auth)}
        (root / 'read.json').write_text(canonical(plan))
        with patch.object(ClockStamp, 'read', return_value=stamp(90)):
            scheduled.seed(root, 'fixture-advisory', {'live': 100}, scope_digest=_hash(canonical(plan)))
        with closing(OfflineTaskStore(root / 'tasks.db', existing_only=True)) as store:
            ticket, = PullScheduler(store).snapshot(90).future
        with (patch.dict(os.environ, {'PATH': os.defpath}),
              patch.object(ClockStamp, 'read', return_value=stamp(100)),
              patch.object(scheduled, 'time_ns', return_value=100 * 10**9),
              patch.object(scheduled, 'native_binary', side_effect=AssertionError('unexpected PATH discovery')),
              patch.object(scheduled, 'observe', new_callable=AsyncMock) as read):
            scheduled.callback(root, unit_id(ticket), stamp(90))
            scheduled.callback(root, unit_id(ticket), stamp(90))
            read.assert_awaited_once()
            self.assertEqual(read.call_args.args[:2], (str(binary), auth))
            self.assertEqual(read.call_args.kwargs['expected_account'], 'fixture-account')
        rows = [json.loads(line) for line in (root / 'callbacks.jsonl').read_text().splitlines()]
        self.assertEqual([row['result'] for row in rows], ['account-advisory-observed', 'wake-already-claimed'])

    def test_missing_systemd_start_timestamp_is_reported_as_unknown(self):
        from types import SimpleNamespace
        from experiments.live.systemd_wake_trial import duration

        row = {'result': 'shadow-observed', 'entry_wall_ns': 100 * 10**9, 'entry_monotonic_ns': 90 * 10**9,
               'controller_seconds': 0.01, 'user_cpu_seconds': 0.01, 'system_cpu_seconds': 0, 'max_rss_kib': 100}
        output = 'ExecMainStartTimestampMonotonic=0\nMainPID=0\nResult=success\n'
        with patch('experiments.live.systemd_wake_trial.systemctl', return_value=SimpleNamespace(stdout=output)):
            self.assertIsNone(duration(row, 'unit', 100, 20 * 10**9)['systemd_exec_to_controller_entry_ms'])
