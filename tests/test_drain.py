from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from continuum.drain import BoundaryEvent, DrainEpisode, DrainStatus, Effect, Operation, Signal
from continuum.lifecycle import ContractError, ExecutionBinding, RequestContract, State
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore


class DrainTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.store=OfflineTaskStore(Path(self.temp.name)/'state.db'); self.addCleanup(self.store.close)
        self.ctl=SimulationController(self.store); self.provider=FakeProvider('fake:codex')
        c=RequestContract('task',1,'request','scope',('tests','review'),200,4,True,'e'*64,'f'*64,'ws','grant',('read','write'),('code',))
        b=ExecutionBinding(self.provider.name,'account','session','ws','config','auth','binding',1,'grant',('read','write'),('code',))
        self.running=self.ctl.start(self.provider,self.ctl.activate(self.provider,c,b,0,explicit_opt_in=True),1)
        self.task=self.ctl.drain(self.provider,self.running,10).task

    def episode(self, operations=(), **kw):
        args=dict(at=10,deadline=30,operations=operations,inventory_complete=True,inventory_receipt='inventory')
        args.update(kw); return DrainEpisode(self.task,**args)

    def event(self,e,seq,signal,op=None,at=11,**kw):
        args=dict(fence=e.fence,sequence=seq,at=at,signal=signal,receipt=f'receipt-{seq}',operation_id=op)
        args.update(kw); return BoundaryEvent(**args)

    def persist(self,e,now=15,task=None,provider=None):
        return e.persist(self.ctl,provider or self.provider,task or self.task,now,due_at=100)

    def test_empty_inventory_requires_explicit_boundary(self):
        e=self.episode(); self.assertEqual(self.persist(e).disposition,'waiting')
        e.accept(self.event(e,1,Signal.QUIESCENT,at=16),now=16)
        r=self.persist(e,17); self.assertEqual(r.task.state,State.WAITING)
        self.assertEqual(r.task.binding,self.task.binding); self.assertEqual(r.task.contract,self.task.contract)
        self.assertIsNotNone(self.store.pending_wake('task',1))
        with self.assertRaises(ContractError): self.persist(e,18)

    def test_read_mutation_and_unknown_require_settlement(self):
        e=self.episode(tuple(Operation(x,y) for x,y in zip(('r','m','u'),Effect)))
        for i,op in enumerate(('r','m','u'),1):
            self.assertEqual(e.accept(self.event(e,i,Signal.SETTLED,op),now=11),DrainStatus.DRAINING)
        self.assertFalse(e.pending)
        e.accept(self.event(e,4,Signal.QUIESCENT),now=11)
        self.assertEqual(self.persist(e).task.state,State.WAITING)

    def test_boundary_with_pending_mutation_blocks(self):
        e=self.episode((Operation('m',Effect.MUTATION),))
        self.assertEqual(e.accept(self.event(e,1,Signal.QUIESCENT),now=11),DrainStatus.BLOCKED)
        r=self.persist(e); self.assertEqual(r.task.state,State.BLOCKED)
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertIsNone(r.task.checkpoint_ref)

    def test_uncertain_operation_and_forced_interruption(self):
        for signal,op,reason in ((Signal.UNCERTAIN,'m','operation-outcome-uncertain'),(Signal.FORCED,None,'forced-interruption')):
            e=self.episode((Operation('m',Effect.MUTATION),))
            e.accept(self.event(e,1,signal,op),now=11)
            self.assertEqual((e.status,e.reason),(DrainStatus.BLOCKED,reason))
        self.assertEqual(self.persist(e).task.state,State.BLOCKED)

    def test_incomplete_inventory_and_untracked_settlement(self):
        e=self.episode(inventory_complete=False); self.assertEqual(e.reason,'inventory-unverified')
        e=self.episode(); e.accept(self.event(e,1,Signal.SETTLED,'foreign'),now=11)
        self.assertEqual(e.reason,'untracked-operation')
        self.assertEqual(self.persist(e).task.state,State.BLOCKED)

    def test_deadline_exclusive_even_after_boundary(self):
        e=self.episode(); e.accept(self.event(e,1,Signal.QUIESCENT),now=11)
        r=self.persist(e,30); self.assertEqual((r.task.state,r.reason),(State.BLOCKED,'drain-deadline-expired'))
        self.assertIsNone(self.store.pending_wake('task',1))

    def test_late_event_cannot_backdate_ready(self):
        e=self.episode(); e.accept(self.event(e,1,Signal.QUIESCENT),now=30)
        self.assertEqual(e.status,DrainStatus.BLOCKED)
        with self.assertRaises(ContractError): e.expire(29)

    def test_new_activity_invalidates_boundary(self):
        e=self.episode(); e.accept(self.event(e,1,Signal.QUIESCENT),now=11)
        e.accept(self.event(e,2,Signal.NEW_OPERATION,'new'),now=12)
        self.assertEqual(self.persist(e).reason,'operation-started-after-drain')

    def test_fences_sequence_receipt_and_event_time(self):
        e=self.episode((Operation('r',Effect.READ),))
        first=self.event(e,1,Signal.SETTLED,'r')
        for bad in (replace(first,fence=replace(e.fence,epoch=2)),replace(first,fence=replace(e.fence,attempt=2)),replace(first,fence=replace(e.fence,revision=0)),replace(first,fence=replace(e.fence,generation=2)),replace(first,sequence=2),replace(first,at=12),replace(first,receipt='inventory')):
            with self.subTest(bad=bad),self.assertRaises(ContractError): e.accept(bad,now=11)
        e.accept(first,now=11)
        with self.assertRaises(ContractError): e.accept(first,now=11)
        with self.assertRaises(ContractError): e.accept(self.event(e,2,Signal.QUIESCENT,at=10),now=11)
        e.accept(self.event(e,2,Signal.QUIESCENT),now=11)
        self.assertEqual(e.status,DrainStatus.READY)

    def test_stale_task_and_unsupported_provider(self):
        e=self.episode(); e.accept(self.event(e,1,Signal.QUIESCENT),now=11)
        with self.assertRaises(ContractError): self.persist(e,task=self.running)
        self.assertEqual(self.persist(e,provider=replace(self.provider,pause=False)).task.state,State.BLOCKED)

    def test_invalid_inventory_and_deadlines(self):
        for kw in ({'deadline':10},{'deadline':201},{'inventory_complete':1},{'at':9},{'operations':(Operation('r',Effect.READ),)*2}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): self.episode(**kw)
        with self.assertRaises(ContractError): DrainEpisode(self.running,at=10,deadline=30,operations=(),inventory_complete=True,inventory_receipt='i')


if __name__=='__main__': unittest.main()
