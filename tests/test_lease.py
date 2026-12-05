"""M4.2 synthetic lease/receipt fences using disposable Git fixtures."""
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from unittest.mock import patch

import test_reconciliation
from continuum.handoff import NATIVE_SIGNAL
from continuum.lease import LeaseCoordinator, LaunchReceipt
from continuum.lifecycle import Action, ContractError, State
from continuum.portability import fingerprint
from continuum.reconciliation import HostState
from continuum.scheduler import PullScheduler
from continuum.store import OfflineTaskStore


class LeaseTests(unittest.TestCase):
    setUp=test_reconciliation.ReconciliationTests.setUp
    git=test_reconciliation.ReconciliationTests.git
    dirty=test_reconciliation.ReconciliationTests.dirty
    episode=test_reconciliation.ReconciliationTests.episode
    capture=test_reconciliation.ReconciliationTests.capture
    waiting=test_reconciliation.ReconciliationTests.waiting
    report=test_reconciliation.ReconciliationTests.report

    def coord(self): return LeaseCoordinator(self.store)

    def ticket(self,now=100): return PullScheduler(self.store).snapshot(now).due[0]

    def claim(self,now=100,ttl=30): return self.coord().claim(self.ticket(now),now,ttl=ttl)

    def issue(self,lease,t,now=100,**kw):
        args=dict(root=self.root,explicitly_authorized=True,quota_ready=True,observation=self.report(t,now))
        args.update(kw)
        return self.coord().issue(lease,now,**args)

    def receipt(self,r,now=101,**kw):
        fields=dict(state=HostState.ACTIVE,launch_digest='b'*64); fields.update(kw)
        return LaunchReceipt(fingerprint(r.candidate),self.report(r.task,now,**fields))

    def test_reopen_exclusive_claim_and_exact_one_shot_issue(self):
        t=self.waiting(); ticket=self.ticket(); lease=self.claim()
        self.assertIsNotNone(lease); self.assertIsNone(self.claim())
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.assertEqual(self.coord().current('task',1),lease)
        with self.assertRaises(ContractError): self.store.reconcile(t,100,observation=self.report(t))
        result=self.issue(lease,t)
        c=result.candidate; self.assertEqual((result.task.state,result.task.attempt),(State.RESUMING,t.attempt+1))
        self.assertEqual((c.continuation.session_id,c.continuation.signal,c.continuation.binding_digest),
                         (t.binding.session_id,NATIVE_SIGNAL,fingerprint(t.binding)))
        self.assertEqual(c.resuming_digest,fingerprint(result.task))
        self.assertIsNone(self.store.pending_wake('task',1))
        issued=self.coord().current('task',1); self.assertEqual(issued.command_digest,fingerprint(c))
        with self.assertRaises(ContractError): self.issue(lease,t)
        self.assertIsNone(self.coord().claim(ticket,131))

    def test_expired_unissued_lease_can_be_replaced(self):
        t=self.waiting(); a=self.claim(ttl=5)
        self.assertIsNone(self.claim(104)); b=self.claim(105)
        self.assertNotEqual(a.token,b.token)
        with self.assertRaises(ContractError): self.issue(a,t,105)
        self.assertIsNotNone(self.issue(b,t,105).candidate)

    def test_issued_expiry_never_reissues_and_ambiguity_blocks(self):
        t=self.waiting(); ticket=self.ticket(); l=self.claim(ttl=1); r=self.issue(l,t)
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        issued=self.coord().current('task',1)
        self.assertIsNone(self.coord().claim(ticket,101))
        with self.assertRaises(ContractError): self.store.reconcile(r.task,101)
        a=self.coord().resolve(issued,101)
        self.assertEqual((a.task.state,a.task.attempt,a.action),(State.BLOCKED,r.task.attempt,Action.BLOCK))
        self.assertIsNone(self.coord().current('task',1))
        with self.assertRaises(ContractError): self.coord().resolve(issued,102)

    def test_receipt_exact_command_and_active_confirmation(self):
        t=self.waiting(); r=self.issue(self.claim(),t)
        l=self.coord().current('task',1); receipt=self.receipt(r)
        with self.assertRaises(ContractError): self.coord().resolve(l,101,receipt=replace(receipt,command_digest='0'*64))
        self.assertEqual(self.store.get('task',1),r.task)
        a=self.coord().resolve(l,101,receipt=receipt,root=self.root,explicitly_authorized=True)
        self.assertEqual((a.task.state,a.task.attempt,a.task.contract,a.task.binding),(State.RUNNING,r.task.attempt,t.contract,t.binding))
        self.assertIsNone(self.coord().current('task',1))
        with self.assertRaises(ContractError): self.coord().resolve(l,101,receipt=receipt)

    def test_quota_unknown_does_not_consume_wake(self):
        t=self.waiting(); l=self.claim(); wake=self.store.pending_wake('task',1)
        for quota in (False,None):
            a=self.issue(l,t,quota_ready=quota)
            self.assertIsNone(a.candidate); self.assertEqual(a.task,t)
            self.assertEqual(self.store.pending_wake('task',1),wake)
            self.assertEqual(self.coord().current('task',1),l)
        self.assertIsNotNone(self.issue(l,t).candidate)

    def test_native_active_or_workspace_changed_blocks(self):
        t=self.waiting(); l=self.claim()
        r=self.issue(l,t,observation=self.report(t,state=HostState.ACTIVE))
        self.assertEqual(r.task.state,State.BLOCKED); self.assertIsNone(r.candidate)
        self.assertIsNone(self.coord().current('task',1))

    def test_workspace_changed_blocks(self):
        t=self.waiting(); l=self.claim(); (self.root/'a.py').write_text('external')
        r=self.issue(l,t)
        self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'workspace-unverified'))
        self.assertIsNone(r.candidate)

    def test_cancel_and_deferral_invalidate_lease(self):
        t=self.waiting(); l=self.claim()
        event=self.ctl._event(t,Action.DEFER,101,checkpoint_ref=t.checkpoint_ref,wake_ref='later')
        updated=self.store.apply(event,due_at=120)
        self.assertIsNone(self.coord().current('task',1))
        with self.assertRaises(ContractError): self.issue(l,t,101)
        newer=self.claim(120); self.ctl.stop(updated,121,action=Action.CANCEL)
        with self.assertRaises(ContractError): self.issue(newer,updated,121)
        self.assertIsNone(self.coord().current('task',1))

    def test_concurrent_connections_one_lease(self):
        self.waiting(); ticket=self.ticket(); gate=Barrier(2)
        def worker():
            store=OfflineTaskStore(self.path,existing_only=True)
            try:
                gate.wait(timeout=10)
                return LeaseCoordinator(store).claim(ticket,100)
            finally: store.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=pool.submit(worker),pool.submit(worker)
            result=[a.result(timeout=20),b.result(timeout=20)]
        self.assertEqual(sum(x is not None for x in result),1)
        self.assertIn(self.coord().current('task',1),result)

    def test_issue_transaction_failure_restores_lease_and_wake(self):
        t=self.waiting(); l=self.claim(); before=self.store.pending_wake('task',1)
        with patch.object(self.store,'_journal',side_effect=RuntimeError('injected')):
            with self.assertRaises(RuntimeError): self.issue(l,t)
        self.assertEqual(self.store.get('task',1),t)
        self.assertEqual(self.store.pending_wake('task',1),before)
        self.assertEqual(self.coord().current('task',1),l)
        self.assertIsNotNone(self.issue(l,t).candidate)

    def test_v1_upgrade_preserves_task_and_wake(self):
        t=self.waiting(); before=self.store.history('task',1); wake=self.store.pending_wake('task',1)
        with self.store._transaction():
            self.store.db.execute('DROP TABLE quota_checks')
            self.store.db.execute('DROP TABLE leases')
            self.store.db.execute('PRAGMA user_version=1')
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0],3)
        self.assertEqual((self.store.get('task',1),self.store.history('task',1),self.store.pending_wake('task',1)),(t,before,wake))
        self.assertIsNotNone(self.claim())

    def test_corrupt_lease_fails_closed(self):
        t=self.waiting(); l=self.claim()
        self.store.db.execute("UPDATE leases SET payload='{}'")
        with self.assertRaises(ContractError): self.issue(l,t)
        with self.assertRaises(ContractError): self.claim()
        self.assertEqual(self.store.get('task',1),t)

    def test_early_forged_and_expired_claims(self):
        self.waiting(); ticket=self.ticket()
        for now in (99,200): self.assertIsNone(self.coord().claim(ticket,now))
        self.assertIsNone(self.coord().claim(replace(ticket,task_digest='0'*64),100))
        with self.assertRaises(ContractError): self.coord().claim(ticket,100,ttl=121)


if __name__=='__main__': unittest.main()
