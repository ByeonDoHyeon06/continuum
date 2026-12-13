"""Offline user-timer projection over the existing scheduler and lease."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import unittest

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
