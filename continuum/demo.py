"""Reproducible offline demonstration. No provider or scheduler is contacted."""
from pathlib import Path
from tempfile import TemporaryDirectory

from .lifecycle import ExecutionBinding, RequestContract
from .portability import TransferIntent
from .simulation import FakeProvider, SimulationController
from .store import OfflineTaskStore


def run_demo():
    """Exercise both paths on separate temporary databases; return mock traces."""
    traces = {}
    for transfer in (False, True):
        with TemporaryDirectory() as directory:
            store = OfflineTaskStore(Path(directory) / 'state.db')
            try:
                controller = SimulationController(store)
                a, b = FakeProvider('fake:source'), FakeProvider('fake:destination')
                c = RequestContract('demo-task', 1, 'demo-request', 'demo-scope', ('verify',),
                                    100, 3, True, 'a'*64, 'b'*64, 'demo-workspace',
                                    'demo-grant-1', ('read',), ('code',))
                source = ExecutionBinding(a.name, 'demo-account-a', 'demo-session-a', c.workspace_id,
                                          'demo-config-a', 'demo-auth-a', 'demo-binding-a', 1,
                                          c.authorization_ref, ('read',), ('code',))
                t = controller.activate(a, c, source, 1, explicit_opt_in=True)
                states = [t.state.value]
                t = controller.start(a, t, 2); states.append(t.state.value)
                t = controller.drain(a, t, 3).task; states.append(t.state.value)
                t = controller.checkpoint(a, t, 4, due_at=10, data_classes=('code',)).task
                states.append(t.state.value)
                if transfer:
                    destination = ExecutionBinding(b.name, 'demo-account-b', 'demo-session-b', c.workspace_id,
                                                   'demo-config-b', 'demo-auth-b', 'demo-binding-b', 2,
                                                   'demo-grant-2', ('read',), ('code',))
                    intent = TransferIntent('demo-transfer', c.task_id, c.generation, source.binding_id,
                                            source.ownership_epoch, t.revision, t.attempt, t.checkpoint_digest,
                                            b.name, destination.account_ref, c.workspace_id,
                                            destination.config_fingerprint, destination.authority_fingerprint,
                                            destination.authority_ref, ('read',), ('code',), 90)
                    t = controller.prepare_transfer(a, b, t, intent, 5, explicit_approval=True)
                    states.append(t.state.value)
                    t = controller.bind_destination(b, t, destination, 6, quota_ready=True)
                    active = b
                else:
                    t = controller.begin_resume(a, t, 10, quota_ready=True).task
                    active = a
                states.append(t.state.value)
                t = controller.launched(active, t, 11); states.append(t.state.value)
                t = controller.complete(active, t, 12, passed_criteria=('verify',)); states.append(t.state.value)
                traces['explicit-transfer' if transfer else 'same-session'] = {
                    'mode': 'simulation-only', 'states': states, 'task_id': t.contract.task_id,
                    'session': t.binding.session_id, 'ownership_epoch': t.ownership_epoch,
                    'pending_wake': store.pending_wake(c.task_id, c.generation) is not None,
                }
            finally:
                store.close()
    return traces


if __name__ == '__main__':
    import json
    print(json.dumps(run_demo(), indent=2))
