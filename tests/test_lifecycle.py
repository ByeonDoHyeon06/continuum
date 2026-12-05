from dataclasses import FrozenInstanceError, replace
import unittest
from continuum.lifecycle import (Action, ExecutionBinding, Capabilities, ContractError, Event,
                                 State, Support, RequestContract, reduce, register)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.binding = ExecutionBinding('fake', 'account', 'session', 'workspace', 'config', 'authority',
                                        'binding1', 1, 'grant1', ('write',), ('code',))
        self.contract = RequestContract('task', 1, 'request-ref', 'scope-ref', ('test', 'review'),
                                        100, 3, True, 'a' * 64, 'b' * 64, 'workspace',
                                        'grant1', ('write',), ('code',))
        self.task = register(self.contract, self.binding, 1)

    def event(self, task, action, **kw):
        values = dict(task_id=task.contract.task_id, generation=task.contract.generation,
                      revision=task.revision, attempt=task.attempt, action=action,
                      at=task.updated_at + 1, binding=task.binding,
                      binding_id=task.binding.binding_id if task.binding else None,
                      ownership_epoch=task.ownership_epoch)
        values.update(kw)
        return Event(**values)

    def step(self, task, action, **kw):
        return reduce(task, self.event(task, action, **kw))

    def running(self):
        return self.step(self.task, Action.START)

    def waiting(self):
        return self.step(self.step(self.running(), Action.DRAIN), Action.CHECKPOINT,
                         checkpoint_ref='cp', checkpoint_digest='c'*64, wake_ref='wake1')

    def resuming(self):
        return self.step(self.waiting(), Action.WAKE, quota_ready=True, wake_ref='wake1')

    def test_contract_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            self.contract.scope_ref = 'new-scope'
        self.assertIs(self.running().contract, self.contract)

    def test_contract_rejects_invalid_values(self):
        for changes in ({'opted_in': False}, {'generation': True}, {'schema_version': 2},
                        {'criteria': []}, {'criteria': ('a', 'a')}, {'max_attempts': 0},
                        {'scope_ref': ' '}, {'request_digest': 'invalid'}):
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                replace(self.contract, **changes)
        with self.assertRaises(ContractError):
            register(self.contract, self.binding, 100)
        with self.assertRaises(ContractError):
            Capabilities(observation='verified')
        self.assertEqual(Capabilities().observation, Support.UNKNOWN)

    def test_normal_turn_end_is_not_completion(self):
        t = self.step(self.running(), Action.TURN_ENDED)
        self.assertEqual(t.state, State.RUNNING)
        self.assertIsNone(t.completion_ref)

    def test_completion_requires_all_criteria_and_receipt(self):
        t = self.running()
        for kw in ({}, {'evidence_ref': 'receipt', 'verified_criteria': ('test',)},
                   {'evidence_ref': 'receipt', 'verified_criteria': ('test', 'review', 'other')}):
            with self.subTest(kw=kw), self.assertRaises(ContractError):
                self.step(t, Action.COMPLETE, **kw)
        t = self.step(t, Action.COMPLETE, evidence_ref='receipt', verified_criteria=('test', 'review'))
        self.assertEqual(t.state, State.COMPLETED)
        self.assertEqual(t.completion_ref, 'receipt')

    def test_multiple_resumes_keep_contract_and_count_attempts(self):
        t = self.running()
        for i in (1, 2):
            t = self.step(t, Action.DRAIN)
            t = self.step(t, Action.CHECKPOINT, checkpoint_ref=f'cp{i}', checkpoint_digest='c'*64, wake_ref=f'w{i}')
            t = self.step(t, Action.WAKE, quota_ready=True, wake_ref=f'w{i}')
            t = self.step(t, Action.LAUNCHED, evidence_ref=f'launch{i}')
            self.assertIs(t.contract, self.contract)
            self.assertEqual(t.attempt, i + 1)
            self.assertIsNone(t.wake_ref)
        t = self.step(self.step(t, Action.DRAIN), Action.CHECKPOINT, checkpoint_ref='cp3', checkpoint_digest='c'*64, wake_ref='w3')
        with self.assertRaises(ContractError):
            self.step(t, Action.WAKE, quota_ready=True, wake_ref='w3')

    def test_cancel_and_supersede_fence_all_late_events(self):
        for t in (self.task, self.running(), self.step(self.running(), Action.DRAIN),
                  self.waiting(), self.resuming(), self.step(self.running(), Action.BLOCK)):
            for action in (Action.CANCEL, Action.SUPERSEDE):
                with self.subTest(state=t.state, action=action):
                    late = self.event(t, Action.WAKE, quota_ready=True, wake_ref='wake1')
                    stopped = self.step(t, action)
                    self.assertEqual(stopped.state, State.CANCELED)
                    self.assertIsNone(stopped.wake_ref)
                    with self.assertRaises(ContractError):
                        reduce(stopped, late)

    def test_foreign_and_stale_events(self):
        t = self.running()
        for kw in ({'task_id': 'foreign'}, {'generation': 2}, {'revision': 0}, {'attempt': 0}, {'at': 0}):
            with self.subTest(kw=kw), self.assertRaises(ContractError):
                self.step(t, Action.DRAIN, **kw)

    def test_binding_and_expiry(self):
        for field in ('provider', 'account_ref', 'session_id', 'workspace_id', 'config_fingerprint', 'authority_fingerprint'):
            with self.subTest(field=field), self.assertRaises(ContractError):
                self.step(self.waiting(), Action.WAKE, quota_ready=True, wake_ref='wake1',
                          binding=replace(self.binding, **{field: 'changed'}))
        with self.assertRaises(ContractError):
            self.step(self.task, Action.START, at=100)
        with self.assertRaises(ContractError):
            self.step(self.resuming(), Action.LAUNCHED, at=100, evidence_ref='receipt')
        self.assertEqual(self.step(self.waiting(), Action.CANCEL, at=101).state, State.CANCELED)

    def test_wake_and_checkpoint_guards(self):
        t = self.waiting()
        for kw in ({}, {'wake_ref': 'wake1'}, {'quota_ready': True, 'wake_ref': 'wrong'}):
            with self.subTest(kw=kw), self.assertRaises(ContractError):
                self.step(t, Action.WAKE, **kw)
        with self.assertRaises(ContractError):
            self.step(self.step(self.running(), Action.DRAIN), Action.CHECKPOINT, checkpoint_ref='cp')
        with self.assertRaises(ContractError):
            self.step(t, Action.DEFER, checkpoint_ref='different', wake_ref='wake2')
        with self.assertRaises(ContractError):
            self.step(t, Action.DEFER, checkpoint_ref='cp', checkpoint_digest='c'*64, wake_ref='wake1')
        t = self.step(t, Action.DEFER, checkpoint_ref='cp', wake_ref='wake2')
        with self.assertRaises(ContractError):
            self.step(t, Action.WAKE, quota_ready=True, wake_ref='wake1')

    def test_launch_receipt_and_quota_denial(self):
        t = self.resuming()
        with self.assertRaises(ContractError):
            self.step(t, Action.LAUNCHED)
        t = self.step(t, Action.QUOTA_DENIED, checkpoint_ref='cp', wake_ref='wake2')
        self.assertEqual(t.state, State.WAITING)
        self.assertEqual(t.attempt, 2)
        self.assertEqual(t.wake_ref, 'wake2')

    def test_transition_matrix(self):
        running = self.running()
        draining = self.step(running, Action.DRAIN)
        states = [self.task, running, draining, self.waiting(), self.resuming(),
                  self.step(running, Action.BLOCK), self.step(running, Action.COMPLETE,
                  evidence_ref='receipt', verified_criteria=('test', 'review')),
                  self.step(running, Action.CANCEL), self.step(running, Action.FAIL)]
        edges = {State.REGISTERED: {Action.START}, State.RUNNING: {Action.DRAIN, Action.TURN_ENDED, Action.COMPLETE},
                 State.DRAINING: {Action.CHECKPOINT, Action.TURN_ENDED, Action.COMPLETE},
                 State.WAITING: {Action.DEFER, Action.WAKE}, State.RESUMING: {Action.LAUNCHED, Action.QUOTA_DENIED},
                 State.BLOCKED: set()}
        for t in states:
            for action in Action:
                allowed = t.state in edges and action in edges[t.state] | {Action.BLOCK, Action.CANCEL, Action.SUPERSEDE, Action.FAIL}
                kw = dict(checkpoint_ref='cp', checkpoint_digest='c'*64, wake_ref='wake2', quota_ready=True,
                          evidence_ref='receipt', verified_criteria=('test', 'review'))
                if action == Action.WAKE:
                    kw['wake_ref'] = t.wake_ref
                with self.subTest(state=t.state, action=action):
                    if allowed:
                        self.assertEqual(self.step(t, action, **kw).revision, t.revision + 1)
                    else:
                        with self.assertRaises(ContractError):
                            self.step(t, action, **kw)


if __name__ == '__main__':
    unittest.main()
