from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from continuum.lifecycle import Action, ContractError, ExecutionBinding, RequestContract, State, Support
from continuum.portability import TransferIntent
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'state.db'
        self.store = OfflineTaskStore(self.path)
        self.addCleanup(lambda: self.store.close())
        self.controller = SimulationController(self.store)
        self.a, self.b = FakeProvider('fake:a'), FakeProvider('fake:b')
        self.contract = RequestContract('task', 1, 'request', 'scope', ('tests', 'review'),
                                        100, 4, True, 'a'*64, 'b'*64, 'ws', 'grant1', ('read','write'), ('code',))
        self.source = ExecutionBinding('fake:a', 'acct-a', 'session-a', 'ws', 'cfg-a', 'auth-a', 'binding-a', 1, 'grant1', ('read','write'), ('code',))
        self.destination = ExecutionBinding('fake:b', 'acct-b', 'session-b', 'ws', 'cfg-b', 'auth-b', 'binding-b', 2, 'grant2', ('read',), ('code',))

    def reopen(self):
        self.store.close()
        self.store = OfflineTaskStore(self.path)
        self.controller = SimulationController(self.store)

    def active(self):
        t = self.controller.activate(self.a, self.contract, self.source, 1, explicit_opt_in=True)
        return self.controller.start(self.a, t, 2)

    def waiting(self):
        t = self.controller.drain(self.a, self.active(), 3).task
        return self.controller.checkpoint(self.a, t, 4, due_at=10, passed_criteria=('tests',), data_classes=('code',)).task

    def intent(self, task):
        return TransferIntent('transfer', 'task', 1, 'binding-a', 1, task.revision, task.attempt,
                              task.checkpoint_digest, 'fake:b', 'acct-b', 'ws', 'cfg-b', 'auth-b',
                              'grant2', ('read',), ('code',), 90)

    def prepared(self):
        t = self.waiting()
        return self.controller.prepare_transfer(self.a, self.b, t, self.intent(t), 5, explicit_approval=True)

    def test_activation_requires_opt_in_and_fake_provider(self):
        self.assertEqual(self.a.capabilities.exact_resume, Support.MOCKED)
        self.assertEqual(self.a.capabilities.scheduler, Support.UNSUPPORTED)
        with self.assertRaises(ContractError): FakeProvider('codex')
        with self.assertRaises(ContractError): self.controller.activate(self.a, self.contract, self.source, 1, explicit_opt_in=False)
        with self.assertRaises(ContractError): self.controller.activate(self.a, self.contract, replace(self.source,provider='codex'), 1, explicit_opt_in=True)
        with self.assertRaises(ContractError): self.controller.activate(object(), self.contract, self.source, 1, explicit_opt_in=True)
        self.assertEqual(self.active().state, State.RUNNING)

    def test_same_session_two_cycles_reopen_and_complete(self):
        t = self.waiting()
        for i in range(2):
            self.reopen()
            self.assertEqual(self.store.get('task', 1), t)
            at = 10 + 10*i
            r = self.controller.begin_resume(self.a, t, at, quota_ready=True)
            self.assertEqual(r.disposition, 'advanced')
            self.assertEqual(r.task.binding, self.source)
            self.reopen()
            t = self.controller.launched(self.a, self.store.get('task', 1), at+1)
            self.assertEqual(t.contract, self.contract)
            self.assertEqual(t.attempt, i+2)
            if i == 0:
                t = self.controller.drain(self.a, t, at+2).task
                t = self.controller.checkpoint(self.a, t, at+3, due_at=20).task
        t = self.controller.complete(self.a, t, 22, passed_criteria=('tests','review'))
        self.assertEqual(t.state, State.COMPLETED)
        self.assertIsNone(self.store.pending_wake('task',1))
        with self.assertRaises(ContractError): self.controller.begin_resume(self.a,t,23,quota_ready=True)

    def test_quota_unknown_due_and_manual_fallback_do_not_mutate(self):
        t = self.waiting()
        for at, ready, expected in ((5, True, 'waiting'), (10, False, 'waiting'), (10, None, 'waiting')):
            self.assertEqual(self.controller.begin_resume(self.a,t,at,quota_ready=ready).disposition, expected)
        for provider in (replace(self.a,observe=False), replace(self.a,resume=False)):
            result = self.controller.begin_resume(provider,t,10,quota_ready=True)
            self.assertEqual((result.disposition,result.task),('manual',t))
        self.assertEqual(self.store.get('task',1),t)
        self.assertEqual(self.store.pending_wake('task',1)['id'],t.wake_ref)
        with self.assertRaises(ContractError): self.controller.begin_resume(self.b,t,10,quota_ready=True)

    def test_pause_unsupported_and_ambiguous_operations(self):
        t = self.active()
        self.assertEqual(self.controller.drain(replace(self.a,pause=False),t,3).disposition,'manual')
        self.assertEqual(self.store.get('task',1),t)
        t = self.controller.drain(self.a,t,3).task
        r = self.controller.checkpoint(self.a,t,4,due_at=10,unresolved_operations=('pending-write',))
        self.assertEqual((r.disposition,r.task.state),('manual',State.BLOCKED))
        self.assertIsNone(self.store.pending_wake('task',1))

    def test_turn_end_and_incomplete_criteria(self):
        t = self.controller.turn_ended(self.a,self.active(),3)
        self.assertEqual(t.state, State.RUNNING)
        for criteria in (('tests',), ('tests','tests'), ('tests','review','other')):
            with self.assertRaises(ContractError): self.controller.complete(self.a,t,4,passed_criteria=criteria)
        self.assertEqual(self.store.get('task',1),t)

    def test_stale_snapshot_and_cancel_fence(self):
        t = self.waiting()
        canceled = self.controller.stop(t,5,action=Action.CANCEL)
        self.assertEqual(canceled.state,State.CANCELED)
        self.assertIsNone(self.store.pending_wake('task',1))
        with self.assertRaises(ContractError): self.controller.begin_resume(self.a,t,10,quota_ready=True)

    def test_transfer_explicit_approval_and_unsupported_target(self):
        t = self.waiting(); intent = self.intent(t)
        with self.assertRaises(ContractError): self.controller.prepare_transfer(self.a,self.b,t,intent,5,explicit_approval=False)
        with self.assertRaises(ContractError): self.controller.prepare_transfer(self.a,replace(self.b,transfer=False),t,intent,5,explicit_approval=True)
        with self.assertRaises(ContractError): self.controller.prepare_transfer(self.a,self.b,t,replace(intent,destination_provider='codex'),5,explicit_approval=True)
        self.assertEqual(self.store.get('task',1),t)

    def test_cross_provider_candidate_restart_and_completion(self):
        p = self.prepared()
        self.assertEqual((p.state,p.binding,p.ownership_epoch),(State.TRANSFERRING,None,2))
        self.assertIsNone(self.store.pending_wake('task',1))
        self.reopen(); p = self.store.get('task',1)
        with self.assertRaises(ContractError): self.controller.bind_destination(self.b,p,self.destination,6,quota_ready=False)
        with self.assertRaises(ContractError): self.controller.bind_destination(self.a,p,self.destination,6,quota_ready=True)
        t = self.controller.bind_destination(self.b,p,self.destination,6,quota_ready=True)
        self.assertEqual((t.contract,t.binding,t.attempt),(self.contract,self.destination,2))
        with self.assertRaises(ContractError): self.controller.bind_destination(self.b,p,self.destination,6,quota_ready=True)
        with self.assertRaises(ContractError): self.controller.launched(self.a,t,7)
        self.reopen(); t = self.controller.launched(self.b,self.store.get('task',1),7)
        t = self.controller.complete(self.b,t,8,passed_criteria=('tests','review'))
        self.assertEqual(t.state,State.COMPLETED)

    def test_cancel_pending_transfer(self):
        p = self.prepared()
        canceled = self.controller.stop(p,6,action=Action.CANCEL)
        self.assertEqual(canceled.state,State.CANCELED)
        with self.assertRaises(ContractError): self.controller.bind_destination(self.b,p,self.destination,7,quota_ready=True)

    def test_rejects_real_binding_loaded_from_store(self):
        real = self.store.register(self.contract,replace(self.source,provider='codex'),1)
        with self.assertRaises(ContractError): self.controller.stop(real,2,action=Action.CANCEL)
        with self.assertRaises(ContractError): self.controller.start(self.a,real,2)
        self.assertEqual(self.store.get('task',1),real)


if __name__ == '__main__':
    unittest.main()
