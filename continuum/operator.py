"""M1.5 local, simulation-only operator. Output is allowlisted metadata."""
import json

from .codec import decode, canonical
from .lifecycle import Action, ContractError, Event, TERMINAL, _integer
from .store import OfflineTaskStore


def _summary(task, due_at):
    return {'mode': 'simulation-only', 'schema_version': 1,
            'generation': task.contract.generation, 'revision': task.revision,
            'state': task.state.value, 'attempt': task.attempt,
            'max_attempts': task.contract.max_attempts,
            'ownership_epoch': task.ownership_epoch, 'updated_at': task.updated_at,
            'expires_at': task.contract.expires_at, 'checkpoint_present': task.checkpoint_ref is not None,
            'wake_due_at': due_at, 'pending_transfer': task.pending_transfer_digest is not None,
            'terminal': task.state in TERMINAL}


def _events(rows):
    """Never expose arbitrary refs, paths, criteria, raw payload or receipts."""
    result = []
    for row in rows:
        payload = json.loads(row['payload'])
        kind = row['kind']
        if kind == 'event':
            event = decode(Event, canonical(payload['event']))
            at, action = event.at, event.action.value
        elif kind in ('register', 'prepare', 'bind'):
            at, action = payload['at'], kind
        else:
            raise ContractError('unknown journal event kind')
        _integer(at)
        result.append({'revision': row['revision'], 'action': action, 'at': at})
    return result


class OfflineOperator:
    def __init__(self, store: OfflineTaskStore):
        self.store = store

    def status(self, task_id, generation):
        task, due_at, _ = self.store.inspect_simulation(task_id, generation)
        return _summary(task, due_at)

    def history(self, task_id, generation):
        task, due_at, rows = self.store.inspect_simulation(task_id, generation)
        return {'task': _summary(task, due_at), 'events': _events(rows)}

    def cancel(self, task_id, generation, *, expected_revision, at, confirmed):
        if confirmed is not True:
            raise ContractError('explicit cancellation required')
        _integer(expected_revision)
        _integer(at)
        task, _, _ = self.store.inspect_simulation(task_id, generation)
        if task.revision != expected_revision:
            raise ContractError('stale operator revision')
        if task.state in TERMINAL:
            raise ContractError('terminal task')
        event = Event(task_id, generation, task.revision, task.attempt, Action.CANCEL,
                      at, task.binding.binding_id if task.binding else None,
                      task.ownership_epoch, binding=task.binding)
        # apply reloads and CAS-checks the exact revision inside its write transaction.
        return _summary(self.store.apply(event), None)
