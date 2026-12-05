from dataclasses import replace
import unittest
from unittest.mock import patch

import test_capture
from continuum.lifecycle import Action, ContractError, State
from continuum.scheduler import PullScheduler, ProjectionCache
from continuum.store import OfflineTaskStore


class SchedulerTests(unittest.TestCase):
    setUp=test_capture.CaptureTests.setUp
    git=test_capture.CaptureTests.git
    dirty=test_capture.CaptureTests.dirty
    episode=test_capture.CaptureTests.episode
    capture=test_capture.CaptureTests.capture

    def waiting(self):
        return self.capture(self.episode(),self.dirty())

    def scheduler(self):
        return PullScheduler(self.store)

    def test_restart_recovers_durable_reservation(self):
        t=self.waiting(); s=self.scheduler().snapshot(20)
        self.assertEqual((s.due,len(s.future),s.next_due_at),((),1,100))
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.assertEqual(self.scheduler().snapshot(20),s)
        self.assertEqual(self.scheduler().snapshot(100).due,s.future)
        self.assertEqual(self.scheduler().validate(s.future[0],100),t)

    def test_missing_duplicate_and_stale_projection(self):
        self.waiting(); scheduler=self.scheduler(); cache=ProjectionCache()
        a=cache.refresh(scheduler,20); ticket=a.add[0]
        self.assertEqual(a.remove,())
        cache.registrations=(ticket,ticket,replace(ticket,wake_id='stale'))
        d=cache.refresh(scheduler,20)
        self.assertEqual((d.add,d.retain,d.remove),((),(ticket,),(ticket,replace(ticket,wake_id='stale'))))
        self.assertEqual(cache.registrations,(ticket,))
        self.assertEqual(cache.refresh(scheduler,20).remove,())
        self.assertEqual(self.store.pending_wake('task',1)['id'],ticket.wake_id)

    def test_cancellation_retires_callback(self):
        t=self.waiting(); scheduler=self.scheduler(); cache=ProjectionCache()
        ticket=cache.refresh(scheduler,20).add[0]
        self.ctl.stop(t,90,action=Action.CANCEL)
        self.assertEqual(cache.refresh(scheduler,100).remove,(ticket,))
        self.assertIsNone(scheduler.validate(ticket,100))
        self.assertEqual(scheduler.snapshot(100).tickets,())

    def test_deferral_replaces_revision_and_wake(self):
        t=self.waiting(); scheduler=self.scheduler(); old=scheduler.snapshot(20).future[0]
        event=self.ctl._event(t,Action.DEFER,30,checkpoint_ref=t.checkpoint_ref,wake_ref='later')
        updated=self.store.apply(event,due_at=120)
        d=scheduler.reconcile((old,),100)
        self.assertEqual(d.remove,(old,))
        self.assertEqual((d.add[0].wake_id,d.add[0].due_at,d.add[0].revision),('later',120,updated.revision))
        self.assertIsNone(scheduler.validate(old,120))
        self.assertIsNone(scheduler.validate(d.add[0],119))
        self.assertEqual(scheduler.validate(d.add[0],120),updated)

    def test_expiry_clock_and_budget(self):
        t=self.waiting(); scheduler=self.scheduler(); ticket=scheduler.snapshot(20).future[0]
        self.assertEqual(scheduler.snapshot(14).excluded[0].reason,'clock-regressed')
        self.assertEqual(scheduler.snapshot(200).excluded[0].reason,'authorization-expired')
        self.assertIsNone(scheduler.validate(ticket,200))
        self.assertIsNotNone(self.store.pending_wake('task',1))
        with self.store._transaction(False):
            _,x=scheduler._entry(replace(t,attempt=t.contract.max_attempts),100)
        self.assertEqual(x.reason,'attempt-budget-exhausted')

    def test_forged_fences_early_and_read_only(self):
        t=self.waiting(); scheduler=self.scheduler(); ticket=scheduler.snapshot(20).future[0]
        before=self.store.history('task',1); wake=self.store.pending_wake('task',1)
        for kw in ({'revision':ticket.revision+1},{'attempt':2},{'epoch':2},{'binding_id':'other'},
                   {'task_digest':'0'*64},{'checkpoint_digest':'0'*64},{'generation':2},{'due_at':99}):
            with self.subTest(kw=kw):
                self.assertIsNone(scheduler.validate(replace(ticket,**kw),100))
        self.assertIsNone(scheduler.validate(ticket,99))
        self.assertEqual(scheduler.validate(ticket,100),t)
        self.assertEqual(scheduler.validate(ticket,100),t)
        self.assertEqual((self.store.history('task',1),self.store.pending_wake('task',1)),(before,wake))

    def test_legacy_checkpoint_excluded(self):
        self.ctl.checkpoint(self.provider,self.task,15,due_at=100)
        s=self.scheduler().snapshot(100)
        self.assertEqual(s.tickets,())
        self.assertEqual(s.excluded[0].reason,'durable-capture-required')

    def test_corrupt_missing_wake_fails_closed(self):
        self.waiting(); scheduler=self.scheduler()
        self.store.db.execute('DELETE FROM wakes')
        with self.assertRaises(ContractError): scheduler.snapshot(100)

    def test_corrupt_projection_does_not_replace_cache(self):
        self.waiting(); scheduler=self.scheduler(); cache=ProjectionCache()
        cache.refresh(scheduler,20); before=cache.registrations
        self.store.db.execute('UPDATE wakes SET due_at=101')
        with self.assertRaises(ContractError): cache.refresh(scheduler,20)
        self.assertEqual(cache.registrations,before)

    def test_bounds_and_invalid_time(self):
        self.waiting(); scheduler=self.scheduler()
        with patch('continuum.scheduler.MAX_TASKS',0):
            with self.assertRaises(ContractError): scheduler.snapshot(20)
        for now in (-1,True,2**63):
            with self.subTest(now=now),self.assertRaises(ContractError): scheduler.snapshot(now)
        with self.assertRaises(ContractError): scheduler.reconcile([],20)
        with self.assertRaises(ContractError): scheduler.validate('wake',20)


if __name__=='__main__': unittest.main()
