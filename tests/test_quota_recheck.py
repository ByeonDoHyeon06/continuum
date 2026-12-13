"""M4.3 durable synthetic recheck, actual SQLite and disposable Git."""
from dataclasses import replace
from fractions import Fraction
import json
import unittest
from unittest.mock import patch

import test_reconciliation
from continuum.eligibility import Failure, RetryConfig
from continuum.lifecycle import Action, ContractError, State, Support
from continuum.lease import LeaseCoordinator
from continuum.portability import fingerprint
from continuum.quota_recheck import QuotaCoordinator, QuotaPolicy, Rule
from continuum.scheduler import PullScheduler
from continuum.store import OfflineTaskStore
from continuum.usage import QuotaScope, UsageSnapshot, Window


class QuotaRecheckTests(unittest.TestCase):
    setUp=test_reconciliation.ReconciliationTests.setUp
    git=test_reconciliation.ReconciliationTests.git
    dirty=test_reconciliation.ReconciliationTests.dirty
    episode=test_reconciliation.ReconciliationTests.episode
    capture=test_reconciliation.ReconciliationTests.capture
    waiting=test_reconciliation.ReconciliationTests.waiting
    report=test_reconciliation.ReconciliationTests.report

    def coord(self): return QuotaCoordinator(self.store)

    def policy(self,t,**kw):
        b=t.binding
        args=dict(scope=QuotaScope(b.provider,b.account_ref,b.config_fingerprint,'fake:quota'),
                  rules=(Rule('short','percent','3','0','2'),Rule('long','requests','3','0','2')),
                  retry=RetryConfig(max_jitter=0))
        args.update(kw); return QuotaPolicy(**args)

    def ticket(self,now=100): return PullScheduler(self.store).snapshot(now).due[0]

    def begin(self,t,now=100,policy=None):
        return self.coord().begin(self.ticket(now),policy or self.policy(t),now)

    def sample(self,p,now,short=90,long=90,*,reset_short=None,reset_long=None,support=Support.MOCKED,complete=True,measured=None):
        at=now if measured is None else measured
        return UsageSnapshot(p.scope,now,support,complete,(
            Window('short','percent',at,short,100,Fraction(0),reset_short),
            Window('long','requests',at,long,100,Fraction(0),reset_long)))

    def finish(self,probe,t,now=100,**kw):
        args=dict(root=self.root,explicitly_authorized=True,observation=self.report(t,now))
        args.update(kw); return self.coord().resolve(probe,now,**args)

    def test_fresh_all_windows_allow_atomic_native_candidate(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100))
        self.assertEqual((r.task.state,r.task.attempt),(State.RESUMING,t.attempt+1))
        self.assertEqual(r.candidate.continuation.session_id,t.binding.session_id)
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertIsNone(self.coord().current('task',1))
        proof=json.loads(self.store.history('task',1)[-1]['payload'])['quota_check']
        self.assertEqual((proof['policy_digest'],proof['attempt']),(fingerprint(p),1))
        self.assertIsNotNone(proof['snapshot_digest'])
        with self.assertRaises(ContractError): self.finish(q,t,snapshot=self.sample(p,100))

    def test_latest_limiting_reset_and_restart_preserve_budget(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100,short=0,long=15,reset_short=130,reset_long=150))
        self.assertEqual((r.task.state,r.task.attempt),(State.WAITING,t.attempt))
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],150)
        self.assertEqual(self.coord().current('task',1).attempts,1)
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        q2=self.begin(r.task,150,p)
        self.assertEqual(q2.ordinal,2)
        r2=self.finish(q2,r.task,150,snapshot=self.sample(p,150))
        self.assertEqual(r2.task.state,State.RESUMING)

    def test_only_limiting_window_reset_used(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100,short=15,long=90,reset_short=125,reset_long=199))
        self.assertEqual(r.task.state,State.WAITING)
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],125)

    def test_stale_or_partial_snapshot_never_issues(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100,measured=99))
        self.assertIsNone(r.candidate)
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],110)
        q=self.begin(r.task,110,p)
        r=self.finish(q,r.task,110,snapshot=self.sample(p,110,complete=False))
        self.assertIsNone(r.candidate)
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],130)

    def test_retry_budget_not_reset_by_restart(self):
        t=self.waiting(); p=self.policy(t,retry=RetryConfig(max_attempts=2,max_jitter=0))
        q=self.begin(t,policy=p); r=self.finish(q,t,failure=Failure.TRANSPORT)
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        q=self.begin(r.task,110,p); self.assertEqual(q.ordinal,2)
        r=self.finish(q,r.task,110,failure=Failure.QUOTA)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'retry-budget-exhausted'))
        self.assertIsNone(self.store.pending_wake('task',1))

    def test_expired_probe_after_restart_is_counted_and_not_stolen(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.assertEqual(self.coord().current('task',1).pending,q)
        self.assertIsNone(self.begin(t,130,p))
        with self.assertRaises(ContractError): self.coord().expire(q,129)
        r=self.coord().expire(q,130)
        self.assertEqual(r.reason,'probe-timeout')
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],140)
        with self.assertRaises(ContractError): self.finish(q,t,130,snapshot=self.sample(p,130))
        self.assertEqual(self.begin(r.task,140,p).ordinal,2)

    def test_retry_after_extends_delay_and_deadline_blocks(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,failure=Failure.QUOTA,retry_after=170)
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],170)
        q=self.begin(r.task,170,p)
        r=self.finish(q,r.task,170,failure=Failure.QUOTA,retry_after=200)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'deadline-before-next-check'))

    def test_fatal_failure_beats_allow(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100),failure=Failure.AUTHENTICATION)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'authentication'))
        self.assertIsNone(r.candidate)

    def test_verified_input_not_accepted_as_synthetic(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100,support=Support.VERIFIED))
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'observation-unsupported'))

    def test_foreign_scope_and_policy_change_and_bypass(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        bad=replace(p,scope=replace(p.scope,account_ref='other'))
        with self.assertRaises(ContractError): self.finish(q,t,snapshot=self.sample(bad,100))
        with self.assertRaises(ContractError): self.begin(t,100,replace(p,fraction='1/5'))
        with self.assertRaises(ContractError): LeaseCoordinator(self.store).claim(self.ticket(),100)
        with self.assertRaises(ContractError): LeaseCoordinator(self.store).issue(q.lease,100,quota_ready=True)
        with self.assertRaises(ContractError): self.store.reconcile(t,100,quota_ready=True)
        event=self.ctl._event(t,Action.DEFER,100,checkpoint_ref=t.checkpoint_ref,wake_ref='bypass')
        with self.assertRaises(ContractError): self.store.apply(event,due_at=101)
        self.assertEqual(self.coord().current('task',1).pending,q)

    def test_atomic_deferral_rollback_and_cancel(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        before=self.store.pending_wake('task',1)
        with patch.object(self.store,'_journal',side_effect=RuntimeError('injected')):
            with self.assertRaises(RuntimeError): self.finish(q,t,failure=Failure.TRANSPORT)
        self.assertEqual(self.store.get('task',1),t)
        self.assertEqual(self.store.pending_wake('task',1),before)
        self.assertEqual(self.coord().current('task',1).pending,q)
        self.ctl.stop(t,101,action=Action.CANCEL)
        self.assertIsNone(self.coord().current('task',1))
        with self.assertRaises(ContractError): self.finish(q,t,snapshot=self.sample(p,101))

    def test_v2_upgrade_preserves_held_lease(self):
        t=self.waiting(); l=LeaseCoordinator(self.store).claim(self.ticket(),100)
        with self.store._transaction():
            self.store.db.execute('DROP TABLE quota_checks')
            self.store.db.execute('PRAGMA user_version=2')
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0],3)
        self.assertEqual(LeaseCoordinator(self.store).current('task',1),l)
        self.assertIsNone(self.coord().current('task',1))

    def test_corrupt_probe_fails_closed(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        self.store.db.execute("UPDATE quota_checks SET payload='{}'")
        with self.assertRaises(ContractError): self.finish(q,t,snapshot=self.sample(p,100))
        with self.assertRaises(ContractError): self.begin(t,100,p)

    def test_partial_rollover_and_continued_denial_keep_cold_wait_reserved(self):
        task = self.waiting()
        policy = self.policy(task)
        first = self.begin(task, policy=policy)
        wait = self.finish(first, task, snapshot=self.sample(
            policy, 100, short=0, long=0, reset_short=120, reset_long=150,
        ))
        self.assertIsNone(wait.candidate)
        self.assertEqual(self.store.pending_wake('task', 1)['due_at'], 150)
        old_ticket = first.lease.ticket
        self.store.close()
        self.store = OfflineTaskStore(self.path, existing_only=True)
        scheduler = PullScheduler(self.store)
        self.assertEqual(scheduler.snapshot(149).due, ())
        self.assertIsNone(scheduler.validate(old_ticket, 150))
        probe = self.begin(wait.task, 150, policy)
        self.assertEqual(probe.ordinal, 2)
        self.assertIsNone(self.begin(wait.task, 150, policy))
        denied = self.finish(probe, wait.task, 150, snapshot=self.sample(
            policy, 150, short=90, long=0,
        ))
        self.assertIsNone(denied.candidate)
        self.assertEqual(denied.task.state, State.WAITING)
        self.assertEqual(self.store.pending_wake('task', 1)['due_at'], 170)
        self.assertIsNone(LeaseCoordinator(self.store).current('task', 1))


if __name__=='__main__': unittest.main()
