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


class MvpOperator:
    """Owner-confirmed Codex registrations while the live execution gate is closed."""

    def __init__(self, store):
        self.store = store

    def register(self, task_id, generation, request_file, workspace, expires_in, *, now, confirmed):
        import hashlib
        from pathlib import Path
        import secrets

        from .lifecycle import ExecutionBinding, MVP_REGISTRATION_PROVIDER, RequestContract

        if confirmed is not True or expires_in < 1:
            raise ContractError('bounded registration confirmation required')
        root = Path(workspace).resolve(strict=True)
        if not root.is_dir():
            raise ContractError('workspace directory required')
        input_path = Path(request_file)
        if input_path.is_symlink() or not input_path.is_file():
            raise ContractError('regular request file required')
        with input_path.open('rb') as stream:
            request = stream.read(65537)
        if not request.strip() or len(request) > 65536:
            raise ContractError('bounded nonempty request required')
        digest = hashlib.sha256(request).hexdigest()
        identity = root.stat()
        workspace_id = hashlib.sha256(canonical([str(root), identity.st_dev, identity.st_ino]).encode()).hexdigest()
        scope = hashlib.sha256(canonical(['codex-registration-only', workspace_id]).encode()).hexdigest()
        grant = 'registration:' + secrets.token_hex(16)
        contract = RequestContract(task_id, generation, 'request:' + digest, 'local-registration',
                                   ('operator-verified-completion',), now + expires_in, 1, True,
                                   digest, scope, workspace_id, grant, (), ())
        binding = ExecutionBinding(MVP_REGISTRATION_PROVIDER, 'unknown', 'unbound', workspace_id,
                                   'unbound', 'operator-registration-only', grant, 1, grant, (), ())
        self.store.register(contract, binding, now)
        return self.status(task_id, generation, now=now)

    def _record(self, task_id, generation):
        from .lifecycle import MVP_REGISTRATION_PROVIDER

        task = self.store._load((task_id, generation))
        if not task.binding or task.binding.provider != MVP_REGISTRATION_PROVIDER:
            raise ContractError('operator registration required')
        return task

    @staticmethod
    def _status(task, now):
        if task.state in TERMINAL:
            reason = task.state.value
        elif now >= task.contract.expires_at:
            reason = 'registration-expired'
        else:
            reason = 'live-execution-gated'
        return _summary(task, None) | {
            'mode': 'codex-registration-only', 'task': task.contract.task_id,
            'wait_reason': reason, 'next_recheck_at': None, 'next_resume_at': None,
            'live_execution_authorized': False, 'native_thread_bound': False,
            'manual_recovery': ('Review history and reconcile any effects in Codex. '
                                'For an independently verified idle Thread, use codex resume <thread-id>.'),
        }

    def status(self, task_id, generation, *, now):
        with self.store._transaction(False):
            return self._status(self._record(task_id, generation), now)

    def history(self, task_id, generation, *, now):
        with self.store._transaction(False):
            task = self._record(task_id, generation)
            return {'task': self._status(task, now), 'events': _events(self.store._history(task))}

    def _list(self):
        from .lifecycle import MVP_REGISTRATION_PROVIDER

        # Bindings retain their provider even when another lifecycle is canceled
        # or has transferred. Read only registrations, never arbitrary refs.
        rows = self.store.db.execute(
            "SELECT task_id, generation FROM bindings WHERE epoch=1 "
            "AND json_extract(payload, '$.provider')=? ORDER BY task_id, generation LIMIT 4097",
            (MVP_REGISTRATION_PROVIDER,),
        ).fetchall()
        if len(rows) > 4096:
            raise ContractError('operator inventory bound exceeded')
        return [self._record(*tuple(row)) for row in rows]

    def listing(self, *, now):
        with self.store._transaction(False):
            return {'mode': 'codex-registration-only',
                    'tasks': [self._status(task, now) for task in self._list()]}

    def cancel(self, task_id, generation, *, expected_revision, now, confirmed):
        if confirmed is not True:
            raise ContractError('explicit cancellation required')
        with self.store._transaction(False):
            task = self._record(task_id, generation)
        if task.revision != expected_revision or task.state in TERMINAL:
            raise ContractError('stale or terminal registration')
        event = Event(task_id, generation, task.revision, task.attempt, Action.CANCEL, now,
                      task.binding.binding_id, task.ownership_epoch, binding=task.binding)
        return self._status(self.store.apply(event), now)

    def cleanup(self, *, now, confirmed):
        if confirmed is not True:
            raise ContractError('explicit cleanup confirmation required')
        with self.store._transaction(False):
            active = [task for task in self._list() if task.state not in TERMINAL]
        for task in active:
            self.cancel(task.contract.task_id, task.contract.generation, expected_revision=task.revision,
                        now=now, confirmed=True)
        return {'mode': 'codex-registration-only', 'retired_registrations': len(active),
                'systemd_units_changed': 0, 'audit_retained': True}
