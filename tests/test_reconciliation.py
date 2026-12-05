from dataclasses import replace
import json
import unittest
from unittest.mock import patch

import test_capture
from continuum.lifecycle import Action, ContractError, State
from continuum.portability import TransferIntent, fingerprint
from continuum.reconciliation import HostObservation, HostState, history_digest
from continuum.store import OfflineTaskStore


class ReconciliationTests(unittest.TestCase):
    # Reuse the disposable Git fixture, not the other suite's test methods.
    setUp=test_capture.CaptureTests.setUp
    git=test_capture.CaptureTests.git
    dirty=test_capture.CaptureTests.dirty
    episode=test_capture.CaptureTests.episode
    capture=test_capture.CaptureTests.capture

    def waiting(self,dirty=True):
        return self.capture(self.episode(),self.dirty() if dirty else ())

    def report(self,t,now=100,**kw):
        e=self.store.capture_evidence('task',1)
        fields=dict(task_digest=fingerprint(t),binding_digest=fingerprint(t.binding),history_digest=history_digest(e),
                    observed_at=now,state=HostState.IDLE,inventory_complete=True,effects_settled=True,receipt_digest='a'*64)
        fields.update(kw); return HostObservation(**fields)

    def recover(self,t,now=100,**kw):
        args=dict(root=self.root,explicitly_authorized=True,quota_ready=True); args.update(kw)
        return self.store.reconcile(t,now,**args)

    def assert_blocked(self,r,reason):
        self.assertEqual((r.task.state,r.reason,r.action),(State.BLOCKED,reason,Action.BLOCK))
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertEqual(self.store.get('task',1),r.task)
        self.assertEqual(json.loads(self.store.history('task',1)[-1]['payload'])['recovery_reason'],reason)

    def test_reopen_waiting_then_confirm_existing_launch(self):
        t=self.waiting(); self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        r=self.recover(t,observation=self.report(t)); self.assertEqual((r.task.state,r.action),(State.RESUMING,Action.WAKE))
        self.assertEqual(r.task.attempt,t.attempt+1); self.assertIsNone(self.store.pending_wake('task',1))
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        t2=r.task; o=self.report(t2,101,state=HostState.ACTIVE,launch_digest='b'*64)
        a=self.recover(t2,101,observation=o)
        self.assertEqual((a.task.state,a.action,a.task.contract,a.task.binding),(State.RUNNING,Action.LAUNCHED,t.contract,t.binding))
        self.assertEqual(a.task.attempt,t2.attempt)
        self.assertEqual(json.loads(self.store.history('task',1)[-1]['payload'])['host_observation']['launch_digest'],'b'*64)
        with self.assertRaises(ContractError): self.recover(t2,101,observation=o)

    def test_ambiguous_launch_is_blocked_without_second_attempt(self):
        t=self.waiting(); t=self.recover(t,observation=self.report(t)).task
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        r=self.recover(t,101,observation=self.report(t,101))
        self.assert_blocked(r,'launch-outcome-uncertain'); self.assertEqual(r.task.attempt,t.attempt)
        self.assertEqual(self.recover(r.task,102).task,r.task)

    def test_missing_host_blocks_and_preserves_checkpoint(self):
        t=self.waiting(); r=self.recover(t)
        self.assert_blocked(r,'host-state-unavailable'); self.assertEqual(r.task.checkpoint_digest,t.checkpoint_digest)

    def test_changed_workspace_blocks_without_mutating_files(self):
        t=self.waiting(); (self.root/'a.py').write_text('external change')
        before=self.git('status','--porcelain=v1','-z'); head=self.git('rev-parse','HEAD')
        self.assert_blocked(self.recover(t,observation=self.report(t)),'workspace-unverified')
        self.assertEqual((self.git('status','--porcelain=v1','-z'),self.git('rev-parse','HEAD')),(before,head))
        self.assertEqual((self.root/'a.py').read_text(),'external change')

    def test_unsettled_effect_blocks_without_workspace_access(self):
        t=self.waiting()
        with patch('continuum.reconciliation.verify_workspace',side_effect=AssertionError):
            self.assert_blocked(self.recover(t,observation=self.report(t,effects_settled=False)),'unresolved-host-effects')

    def test_wrong_binding_and_stale_reports(self):
        t=self.waiting(); o=self.report(t)
        for bad in (replace(o,observed_at=99),replace(o,task_digest='0'*64)):
            with self.assertRaises(ContractError): self.recover(t,observation=bad)
        self.assertEqual(self.store.get('task',1),t)
        self.assert_blocked(self.recover(t,observation=replace(o,binding_digest='0'*64)),'host-binding-or-history-mismatch')

    def test_history_mismatch_blocks(self):
        t=self.waiting(); self.assert_blocked(self.recover(t,observation=self.report(t,history_digest='0'*64)),'host-binding-or-history-mismatch')

    def test_quota_and_due_gate_preserve_wake(self):
        t=self.waiting(); before=self.store.pending_wake('task',1)
        for now,ready in ((99,True),(100,None),(100,False)):
            r=self.recover(t,now,observation=self.report(t,now),quota_ready=ready)
            self.assertEqual((r.task,r.action,r.reason),(t,None,'wake-or-quota-not-ready'))
            self.assertEqual(self.store.pending_wake('task',1),before)

    def test_unauthorized_inspection_blocks(self):
        t=self.waiting()
        with patch('continuum.reconciliation.verify_workspace',side_effect=AssertionError):
            self.assert_blocked(self.recover(t,observation=self.report(t),explicitly_authorized=False),'workspace-inspection-not-authorized')

    def test_uncheckpointed_drain_restart_blocks(self):
        r=self.recover(self.task,20); self.assert_blocked(r,'interrupted-action-unreconciled')
        self.assertIsNone(r.task.checkpoint_ref)

    def test_legacy_bypass_and_transfer_guard(self):
        t=self.waiting(); event=self.ctl._event(t,Action.WAKE,100,wake_ref=t.wake_ref,quota_ready=True)
        with self.assertRaises(ContractError): self.store.apply(event)
        with self.assertRaises(ContractError): self.ctl.begin_resume(self.provider,t,100,quota_ready=True)
        i=TransferIntent('transfer','task',1,'binding',1,t.revision,t.attempt,t.checkpoint_digest,'fake:claude','other','ws','cfg','authority','new-grant',('read',),('code',),180)
        with self.assertRaises(ContractError): self.store.prepare(i,100,source_quiescence_ref='q',native_stop_ref='n',workspace_verified_ref='v')
        t=self.recover(t,observation=self.report(t)).task
        with self.assertRaises(ContractError): self.ctl.launched(self.provider,t,101)
        with self.assertRaises(ContractError): self.store.apply(self.ctl._event(t,Action.QUOTA_DENIED,101,checkpoint_ref=t.checkpoint_ref,wake_ref='new'),due_at=120)
        self.assertEqual(self.store.get('task',1),t)

    def test_expired_recovery(self):
        t=self.ctl.checkpoint(self.provider,self.task,15,due_at=100).task
        self.assert_blocked(self.recover(t,200),'authorization-expired')

    def test_legacy_checkpoint_not_recoverable_by_new_path(self):
        t=self.ctl.checkpoint(self.provider,self.task,15,due_at=100).task
        self.assert_blocked(self.recover(t),'durable-capture-required')

    def test_active_session_cannot_be_resumed_again(self):
        t=self.waiting()
        self.assert_blocked(self.recover(t,observation=self.report(t,state=HostState.ACTIVE)),'source-not-confirmed-idle')

    def test_active_report_without_launch_receipt_blocks(self):
        t=self.waiting(); t=self.recover(t,observation=self.report(t)).task
        self.assert_blocked(self.recover(t,101,observation=self.report(t,101,state=HostState.ACTIVE)),'launch-outcome-uncertain')

    def test_terminal_task_noop(self):
        t=self.waiting(); t=self.ctl.stop(t,20,action=Action.CANCEL)
        before=self.store.history('task',1)
        self.assertEqual(self.recover(t,200).task,t)
        self.assertEqual(self.store.history('task',1),before)

    def test_transaction_rollback_and_stale_snapshot(self):
        t=self.waiting(); o=self.report(t)
        with patch.object(self.store,'_journal',side_effect=RuntimeError('injected')):
            with self.assertRaises(RuntimeError): self.recover(t,observation=o)
        self.assertEqual(self.store.get('task',1),t); self.assertIsNotNone(self.store.pending_wake('task',1))
        a=self.recover(t,observation=o)
        with self.assertRaises(ContractError): self.recover(t,observation=o)
        self.assertEqual(self.store.get('task',1),a.task)

    def test_corrupt_capture_fails_closed(self):
        t=self.waiting(); self.store.db.execute('UPDATE journal SET payload=? WHERE revision=?',('{}',t.revision))
        with self.assertRaises(ContractError): self.recover(t)
        self.assertEqual(self.store.db.execute('SELECT revision FROM tasks').fetchone()[0],t.revision)


if __name__=='__main__': unittest.main()
