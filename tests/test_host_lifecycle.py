"""M4.4 host events and durable holds using disposable Git fixtures."""
import json
from dataclasses import replace
import unittest
from unittest.mock import patch

import test_quota_recheck
from continuum.host_lifecycle import HostEvent, HostLifecycle, Kind
from continuum.lease import LeaseCoordinator, LaunchReceipt
from continuum.lifecycle import Action, ContractError, State
from continuum.portability import fingerprint
from continuum.quota_recheck import QuotaCoordinator
from continuum.reconciliation import HostState
from continuum.scheduler import PullScheduler
from continuum.store import OfflineTaskStore
from continuum.eligibility import RetryConfig


class HostLifecycleTests(unittest.TestCase):
    setUp=test_quota_recheck.QuotaRecheckTests.setUp
    git=test_quota_recheck.QuotaRecheckTests.git
    dirty=test_quota_recheck.QuotaRecheckTests.dirty
    episode=test_quota_recheck.QuotaRecheckTests.episode
    capture=test_quota_recheck.QuotaRecheckTests.capture
    waiting=test_quota_recheck.QuotaRecheckTests.waiting
    report=test_quota_recheck.QuotaRecheckTests.report
    coord=test_quota_recheck.QuotaRecheckTests.coord
    policy=test_quota_recheck.QuotaRecheckTests.policy
    ticket=test_quota_recheck.QuotaRecheckTests.ticket
    begin=test_quota_recheck.QuotaRecheckTests.begin
    sample=test_quota_recheck.QuotaRecheckTests.sample
    finish=test_quota_recheck.QuotaRecheckTests.finish

    def handle(self,t,kind,now,**kw):
        event=HostEvent(fingerprint(t),now,kind,'c'*64,kw.pop('criteria',()))
        return HostLifecycle(self.store).handle(t,event,**kw)

    def online(self,t,now,**kw):
        args=dict(observation=self.report(t,now),authority_current=True,root=self.root,explicitly_authorized=True)
        args.update(kw)
        return self.handle(t,Kind.ONLINE,now,**args)

    def assert_held(self,t,now):
        s=PullScheduler(self.store).snapshot(now)
        self.assertEqual(s.tickets,())
        self.assertEqual(s.excluded[0].reason,'host-unavailable')
        self.assertIsNotNone(self.store.pending_wake('task',1))
        self.assertEqual(self.store.get('task',1),t)

    def test_sleep_reopen_and_revalidate_overdue_wake(self):
        t=self.waiting(); old=self.ticket()
        r=self.handle(t,Kind.SLEEP,90)
        self.assertEqual((r.task.state,r.task.attempt,r.action),(State.WAITING,t.attempt,Action.DEFER))
        self.assertIsNone(PullScheduler(self.store).validate(old,100))
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.assert_held(r.task,120)
        self.assertEqual(self.handle(r.task,Kind.OFFLINE,121).task,r.task)
        online=self.online(r.task,125)
        self.assertEqual((online.task.state,online.task.binding,online.task.contract),(State.WAITING,t.binding,t.contract))
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],125)
        self.assertIsNotNone(self.begin(online.task,125,self.policy(t)))

    def test_interrupted_probe_counts_and_old_callbacks_rejected(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        held=self.handle(t,Kind.RESTART,101).task
        self.assert_held(held,120)
        self.assertEqual(self.coord().current('task',1).attempts,1)
        self.assertIsNone(self.coord().current('task',1).pending)
        self.assertIsNone(LeaseCoordinator(self.store).current('task',1))
        with self.assertRaises(ContractError): self.finish(q,t,102,snapshot=self.sample(p,102))
        r=self.online(held,102)
        self.assertEqual(self.store.pending_wake('task',1)['due_at'],111)
        q2=self.begin(r.task,111,p)
        self.assertEqual(q2.ordinal,2)
        self.assertEqual(self.finish(q2,r.task,111,snapshot=self.sample(p,111)).task.state,State.RESUMING)

    def test_hold_cannot_be_bypassed_with_legacy_recovery_or_deferral(self):
        t=self.waiting(); held=self.handle(t,Kind.OFFLINE,100).task
        event=self.ctl._event(held,Action.DEFER,101,checkpoint_ref=held.checkpoint_ref,wake_ref='bypass')
        with self.assertRaises(ContractError): self.store.apply(event,due_at=102)
        with self.assertRaises(ContractError): self.store.reconcile(held,101,observation=self.report(held,101),quota_ready=True,root=self.root,explicitly_authorized=True)
        self.assert_held(held,102)

    def test_online_requires_authority_and_blocks(self):
        t=self.waiting(); held=self.handle(t,Kind.OFFLINE,90).task
        r=self.online(held,101,authority_current=False)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'authority-unverified'))
        self.assertIsNone(self.store.pending_wake('task',1))

    def test_native_session_already_active_on_return(self):
        t=self.waiting(); held=self.handle(t,Kind.SLEEP,90).task
        r=self.online(held,101,observation=self.report(held,101,state=HostState.ACTIVE))
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'source-not-confirmed-idle'))

    def test_workspace_changed_while_offline(self):
        t=self.waiting(); held=self.handle(t,Kind.SLEEP,90).task
        (self.root/'a.py').write_text('external change')
        r=self.online(held,101)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'workspace-unverified'))
        self.assertEqual((self.root/'a.py').read_text(),'external change')

    def test_native_intervention_retires_pending_probe(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.handle(t,Kind.NATIVE_INTERVENTION,101)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'native-intervention'))
        self.assertIsNone(self.coord().current('task',1))
        self.assertIsNone(LeaseCoordinator(self.store).current('task',1))
        with self.assertRaises(ContractError): self.finish(q,t,101,snapshot=self.sample(p,101))

    def test_issued_candidate_restart_never_reissues(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100))
        lease=LeaseCoordinator(self.store).current('task',1)
        blocked=self.handle(r.task,Kind.RESTART,101)
        self.assertEqual((blocked.task.state,blocked.task.attempt),(State.BLOCKED,r.task.attempt))
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertIsNone(LeaseCoordinator(self.store).current('task',1))
        with self.assertRaises(ContractError): LeaseCoordinator(self.store).resolve(lease,102)

    def test_expiry_and_authority_revocation(self):
        t=self.waiting(); held=self.handle(t,Kind.OFFLINE,90).task
        r=self.handle(held,Kind.OFFLINE,200)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'authorization-expired'))
        self.assertEqual(self.handle(r.task,Kind.AUTHORITY_CHANGED,201).task,r.task)
        self.assertEqual(self.handle(r.task,Kind.CANCEL,202).task.state,State.CANCELED)

    def test_interruption_exhausts_final_probe_budget(self):
        t=self.waiting(); p=self.policy(t,retry=RetryConfig(max_attempts=1,max_jitter=0))
        self.begin(t,policy=p)
        r=self.handle(t,Kind.OFFLINE,101)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'retry-budget-exhausted'))

    def test_cancel_held_task_and_stale_event(self):
        t=self.waiting(); held=self.handle(t,Kind.SLEEP,90).task
        with self.assertRaises(ContractError): self.handle(t,Kind.CANCEL,91)
        canceled=self.handle(held,Kind.CANCEL,91).task
        self.assertEqual(canceled.state,State.CANCELED)
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertEqual(self.handle(canceled,Kind.ONLINE,100).task,canceled)

    def test_completion_requires_original_criteria_and_is_terminal(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.finish(q,t,snapshot=self.sample(p,100))
        l=LeaseCoordinator(self.store).current('task',1)
        receipt=LaunchReceipt(fingerprint(r.candidate),self.report(r.task,101,state=HostState.ACTIVE,launch_digest='b'*64))
        running=LeaseCoordinator(self.store).resolve(l,101,receipt=receipt,root=self.root,explicitly_authorized=True).task
        with self.assertRaises(ContractError): self.handle(running,Kind.COMPLETE,102,criteria=('tests',))
        done=self.handle(running,Kind.COMPLETE,102,criteria=t.contract.criteria).task
        self.assertEqual((done.state,done.contract,done.binding),(State.COMPLETED,t.contract,t.binding))
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertEqual(self.handle(done,Kind.RESTART,103).task,done)

    def test_hold_transaction_failure_rolls_back_probe_and_wake(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        wake=self.store.pending_wake('task',1)
        with patch.object(self.store,'_journal',side_effect=RuntimeError('injected')):
            with self.assertRaises(RuntimeError): self.handle(t,Kind.SLEEP,101)
        self.assertEqual(self.store.get('task',1),t)
        self.assertEqual(self.store.pending_wake('task',1),wake)
        self.assertEqual(self.coord().current('task',1).pending,q)
        self.assertEqual(LeaseCoordinator(self.store).current('task',1),q.lease)

    def test_explicit_permission_change_blocks_before_issue(self):
        t=self.waiting(); p=self.policy(t); q=self.begin(t,policy=p)
        r=self.handle(t,Kind.AUTHORITY_CHANGED,101)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'authority-changed'))
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertIsNone(self.coord().current('task',1))


if __name__=='__main__': unittest.main()
