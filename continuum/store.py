"""SQLite state and authority store for offline and bounded Codex execution."""
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
import os
import json
from pathlib import Path
import sqlite3
import stat

from .codec import canonical, decode, encode
from .lifecycle import (Action, ContractError, Event, ExecutionBinding, EXPERIMENTAL_PROVIDER, NATIVE_WORKSPACE_SCOPE,
                        RequestContract, State, Task, TERMINAL, is_experimental, reduce, register)
from .portability import PortableCheckpoint, TransferIntent, bind_destination, fingerprint, prepare_transfer

APP_ID = 0x434F4E54
SCHEMA_VERSION = 3
QUOTA_DDL = (
    'CREATE TABLE quota_checks (task_id TEXT NOT NULL, generation INTEGER NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(task_id,generation), FOREIGN KEY(task_id,generation) REFERENCES tasks)',
)
LEASE_DDL = (
    'CREATE TABLE leases (task_id TEXT NOT NULL, generation INTEGER NOT NULL, session_digest TEXT NOT NULL UNIQUE, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(task_id,generation), FOREIGN KEY(task_id,generation) REFERENCES tasks)',
)
DDL = (
    'CREATE TABLE tasks (task_id TEXT, generation INTEGER, revision INTEGER NOT NULL, snapshot TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(task_id,generation))',
    'CREATE TABLE grants (id TEXT PRIMARY KEY, task_id TEXT NOT NULL, generation INTEGER NOT NULL, kind TEXT NOT NULL, FOREIGN KEY(task_id,generation) REFERENCES tasks)',
    'CREATE TABLE journal (task_id TEXT, generation INTEGER, revision INTEGER, kind TEXT NOT NULL, payload TEXT NOT NULL, payload_digest TEXT NOT NULL, state_digest TEXT NOT NULL, PRIMARY KEY(task_id,generation,revision), FOREIGN KEY(task_id,generation) REFERENCES tasks)',
    'CREATE TABLE bindings (id TEXT PRIMARY KEY, task_id TEXT NOT NULL, generation INTEGER NOT NULL, epoch INTEGER NOT NULL, payload TEXT NOT NULL, UNIQUE(task_id,generation,epoch), FOREIGN KEY(task_id,generation) REFERENCES tasks)',
    'CREATE TABLE checkpoints (id TEXT PRIMARY KEY, task_id TEXT NOT NULL, generation INTEGER NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL, FOREIGN KEY(task_id,generation) REFERENCES tasks)',
    'CREATE TABLE wakes (id TEXT PRIMARY KEY, task_id TEXT NOT NULL, generation INTEGER NOT NULL, revision INTEGER NOT NULL, epoch INTEGER NOT NULL, binding_id TEXT NOT NULL, due_at INTEGER NOT NULL, retired_revision INTEGER, FOREIGN KEY(task_id,generation) REFERENCES tasks)',
    'CREATE UNIQUE INDEX one_pending_wake ON wakes(task_id,generation) WHERE retired_revision IS NULL',
    'CREATE TABLE transfers (id TEXT PRIMARY KEY, approval_ref TEXT NOT NULL UNIQUE, task_id TEXT NOT NULL, generation INTEGER NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN (\'prepared\',\'bound\',\'aborted\')), FOREIGN KEY(task_id,generation) REFERENCES tasks)',
    'CREATE UNIQUE INDEX one_pending_transfer ON transfers(task_id,generation) WHERE status=\'prepared\'',
)


def _hash(raw):
    return sha256(raw.encode('utf-8')).hexdigest()


def _key(task):
    return task.contract.task_id, task.contract.generation


def _private_file(path, *, existing_only=False):
    """Require a private local directory on POSIX; never follow a DB symlink."""
    path = Path(path).absolute()
    parent = path.parent.stat()
    if os.name != 'posix' or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        raise ContractError('offline store requires an owner-only POSIX directory')
    if not existing_only:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
        raise ContractError('unsafe database file')
    for suffix in ('-wal', '-shm', '-journal'):
        side = Path(str(path) + suffix)
        if side.exists() or side.is_symlink():
            info = side.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
                raise ContractError('unsafe database sidecar')
    return path


class OfflineTaskStore:
    """One connection per controller/thread. No raw snapshot-write API.

    Ingress must be trusted synthetic inputs until authenticated host integration.
    State consistency is not cryptographic protection from a malicious DB owner.
    """
    def __init__(self, path, *, existing_only=False):
        path = _private_file(path, existing_only=existing_only)
        self.db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, isolation_level=None, timeout=5)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute('PRAGMA foreign_keys=ON')
            with self._transaction():
                version = self.db.execute('PRAGMA user_version').fetchone()[0]
                app = self.db.execute('PRAGMA application_id').fetchone()[0]
                if version == app == 0:
                    if existing_only:
                        raise ContractError('uninitialized database')
                    if self.db.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone():
                        raise ContractError('refusing unrelated database')
                    for sql in DDL + LEASE_DDL + QUOTA_DDL:
                        self.db.execute(sql)
                    self.db.execute(f'PRAGMA application_id={APP_ID}')
                    self.db.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
                elif (app, version) == (APP_ID, 1):
                    for sql in LEASE_DDL + QUOTA_DDL:
                        self.db.execute(sql)
                    self.db.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
                elif (app, version) == (APP_ID, 2):
                    for sql in QUOTA_DDL:
                        self.db.execute(sql)
                    self.db.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
                elif (app, version) != (APP_ID, SCHEMA_VERSION):
                    raise ContractError('unsupported database version; migration required')
            if self.db.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
                raise ContractError('WAL unavailable')
            self.db.execute('PRAGMA synchronous=FULL')
            if self.db.execute('PRAGMA quick_check').fetchone()[0] != 'ok' or self.db.execute('PRAGMA foreign_key_check').fetchone():
                raise ContractError('database integrity check failed')
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self, write=True):
        """Protect a consistent read or fence a state change with SQLite."""
        self.db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            if self.db.in_transaction:
                self.db.execute('ROLLBACK')
            raise

    _transaction = transaction  # Internal and historical callers share the same transaction boundary.

    def task_in_transaction(self, task_id, generation):
        if not self.db.in_transaction:
            raise ContractError('task lookup needs a transaction')
        return self._load((task_id, generation))

    def task_id_exists(self, task_id):
        return self._row('SELECT 1 FROM tasks WHERE task_id=?', (task_id,)) is not None

    def _row(self, sql, args):
        return self.db.execute(sql, args).fetchone()

    def _checkpoint(self, task):
        row = self._row('SELECT * FROM checkpoints WHERE id=?', (task.checkpoint_ref,))
        if row is None or (row['task_id'], row['generation'], row['digest']) != (*_key(task), task.checkpoint_digest):
            raise ContractError('missing or foreign checkpoint')
        cp = decode(PortableCheckpoint, row['payload'])
        if fingerprint(cp) != task.checkpoint_digest or cp.checkpoint_id != task.checkpoint_ref or (cp.task_id,cp.generation,cp.request_digest,cp.scope_digest) != (*_key(task),task.contract.request_digest,task.contract.scope_digest):
            raise ContractError('corrupt checkpoint')
        if cp.artifact_manifest_ref.startswith('capture:v1:'):
            self._capture(task,cp)
        return cp

    def _capture(self,task,cp):
        from .capture import CaptureEvidence, PREFIX
        try:
            revision,digest=cp.artifact_manifest_ref[len(PREFIX):].split(':')
            revision=int(revision)
            if not 1<=revision<=task.revision: raise ValueError()
            row=self._row('SELECT * FROM journal WHERE task_id=? AND generation=? AND revision=?',(*_key(task),revision))
            prior=self._row('SELECT * FROM journal WHERE task_id=? AND generation=? AND revision=?',(*_key(task),revision-1))
            if row is None or prior is None or row['kind']!='event' or _hash(row['payload'])!=row['payload_digest'] or _hash(prior['payload'])!=prior['payload_digest']:
                raise ContractError('missing capture journal')
            payload=json.loads(row['payload']); evidence=decode(CaptureEvidence,canonical(payload['capture']))
            if fingerprint(evidence)!=digest or evidence.source.revision+1!=revision or _hash(encode(evidence.source))!=prior['state_digest'] or evidence.checkpoint()!=cp:
                raise ContractError('capture evidence mismatch')
            return evidence
        except (ValueError,TypeError,KeyError,AttributeError) as e:
            raise ContractError('corrupt capture evidence') from e

    def capture_evidence(self,task_id,generation):
        with self._transaction(False):
            return self.capture_for(self._load((task_id,generation)))

    def capture_for(self, task):
        checkpoint = self._checkpoint(task)
        if not checkpoint.artifact_manifest_ref.startswith('capture:v1:'):
            raise ContractError('checkpoint has no capture evidence')
        return self._capture(task, checkpoint)

    def _intent(self, task):
        row = self._row('SELECT * FROM transfers WHERE id=?', (task.last_transfer_ref,))
        if row is None or (row['task_id'], row['generation']) != _key(task):
            raise ContractError('missing or foreign transfer')
        intent = decode(TransferIntent, row['payload'])
        if fingerprint(intent) != row['digest'] or intent.transfer_id != row['id'] or intent.approval_ref != row['approval_ref'] or (intent.task_id,intent.generation) != _key(task):
            raise ContractError('corrupt transfer')
        grant = self._row('SELECT task_id,generation,kind FROM grants WHERE id=?', (intent.approval_ref,))
        if grant is None or tuple(grant) != (*_key(task),'transfer'):
            raise ContractError('corrupt transfer grant')
        if (row['status'] == 'prepared') != (task.state == State.TRANSFERRING) or (task.pending_transfer_digest is not None and task.pending_transfer_digest != row['digest']):
            raise ContractError('inconsistent transfer status')
        return intent

    @staticmethod
    def _wake_expiry(task, payload):
        if not is_experimental(task):
            return task.contract.expires_at
        grant = payload.get('read_grant')
        event = payload.get('event', {})
        if (type(grant) is not dict or event.get('action') != Action.OBSERVE_AT.value
                or task.wake_ref != 'observe:' + _hash(canonical(grant))
                or grant.get('checkpoint') != task.checkpoint_digest
                or grant.get('binding') != fingerprint(task.binding)
                or type(grant.get('expires_at')) is not int):
            raise ContractError('invalid read-only wake grant')
        return grant['expires_at']

    def observation_grant(self, task):
        """Read the verified grant at the task's exact booked revision."""
        if not is_experimental(task) or task.wake_ref is None:
            raise ContractError('task has no observation grant')
        row = self.journal_record(task, task.revision)
        payload = json.loads(row['payload'])
        self._wake_expiry(task, payload)
        return payload['read_grant']

    _read_grant = observation_grant

    def _load(self, key):
        if type(key[0]) is not str or not key[0].strip() or type(key[1]) is not int or not 1 <= key[1] <= (1 << 63)-1:
            raise ContractError('invalid task identity')
        row = self._row('SELECT * FROM tasks WHERE task_id=? AND generation=?', key)
        if row is None:
            raise ContractError('task not found')
        task = decode(Task, row['snapshot'])
        journal = self._row('SELECT * FROM journal WHERE task_id=? AND generation=? ORDER BY revision DESC LIMIT 1', key)
        if _key(task) != key or task.revision != row['revision'] or _hash(row['snapshot']) != row['digest'] or journal is None or (journal['revision'],journal['state_digest']) != (task.revision,row['digest']) or _hash(journal['payload']) != journal['payload_digest']:
            raise ContractError('corrupt task snapshot or journal head')
        grant = self._row('SELECT task_id,generation,kind FROM grants WHERE id=?', (task.contract.authorization_ref,))
        if grant is None or tuple(grant) != (*key,'request'):
            raise ContractError('corrupt request grant')
        if task.binding is not None:
            b = self._row('SELECT * FROM bindings WHERE id=?', (task.binding.binding_id,))
            if b is None or (b['task_id'],b['generation'],b['epoch'],b['payload']) != (*key,task.ownership_epoch,encode(task.binding)):
                raise ContractError('corrupt binding lineage')
        if task.checkpoint_ref is not None:
            self._checkpoint(task)
        wake = self._row('SELECT * FROM wakes WHERE task_id=? AND generation=? AND retired_revision IS NULL', key)
        if (wake is None) != (task.wake_ref is None) or (wake is not None and (wake['id'],wake['epoch'],wake['binding_id'],wake['revision']) != (task.wake_ref,task.ownership_epoch,task.binding.binding_id,task.revision)):
            raise ContractError('corrupt wake intent')
        if wake is not None:
            payload = json.loads(journal['payload'])
            if (journal['kind'] != 'event' or payload.get('due_at') != wake['due_at']
                    or not task.updated_at <= wake['due_at'] < self._wake_expiry(task, payload)):
                raise ContractError('corrupt wake eligibility time')
        if task.last_transfer_ref is not None:
            self._intent(task)
        pending = self._row("SELECT id FROM transfers WHERE task_id=? AND generation=? AND status='prepared'", key)
        if (pending is None) != (task.state != State.TRANSFERRING) or (pending is not None and pending['id'] != task.last_transfer_ref):
            raise ContractError('corrupt pending transfer')
        return task

    def _host_hold(self, task):
        if task.state != State.WAITING:
            return False
        row=self._row('SELECT payload,payload_digest FROM journal WHERE task_id=? AND generation=? AND revision=?',(*_key(task),task.revision))
        if row is None or _hash(row['payload'])!=row['payload_digest']:
            raise ContractError('corrupt host hold journal')
        held=json.loads(row['payload']).get('host_hold',False)
        if type(held) is not bool:
            raise ContractError('invalid host hold')
        return held

    def get(self, task_id, generation):
        with self._transaction(False):
            return self._load((task_id, generation))

    def experimental_inventory(self):
        """Task keys for the local native operator, without exposing the binding tables."""
        rows = self.db.execute(
            "SELECT task_id,generation FROM bindings WHERE epoch=1 "
            "AND json_extract(payload,'$.provider')=? ORDER BY task_id,generation LIMIT 4097",
            (EXPERIMENTAL_PROVIDER,),
        ).fetchall()
        if len(rows) > 4096:
            raise ContractError('experimental inventory bound exceeded')
        return tuple((row['task_id'], row['generation']) for row in rows)

    def journal_record(self, task, revision):
        if type(revision) is not int or not 0 <= revision <= task.revision:
            raise ContractError('invalid task journal revision')
        row = self._row('SELECT * FROM journal WHERE task_id=? AND generation=? AND revision=?',
                        (*_key(task), revision))
        if row is None or _hash(row['payload']) != row['payload_digest']:
            raise ContractError('corrupt task journal record')
        return dict(row)

    def experimental_grants(self, task, kind):
        return tuple(row['id'] for row in self.db.execute(
            'SELECT id FROM grants WHERE task_id=? AND generation=? AND kind=? LIMIT 2',
            (*_key(task), kind),
        ))

    def record_experimental_grant(self, task, kind, grant):
        if not self.db.in_transaction or not is_experimental(task) or self._load(_key(task)) != task:
            raise ContractError('experimental grant needs current transactional state')
        self.db.execute('INSERT INTO grants VALUES(?,?,?,?)', (grant, *_key(task), kind))

    def has_task_lease(self, task):
        return self._row('SELECT 1 FROM leases WHERE task_id=? AND generation=?', _key(task)) is not None

    def apply_experimental_event(self, task, event, *, due_at=None, read_grant=None, metadata=None):
        """Commit a runtime event with its evidence in the caller's fenced transaction."""
        if (not self.db.in_transaction or not is_experimental(task)
                or event.action not in (Action.OBSERVE_AT, Action.RETIRE_OBSERVATION,
                                        Action.AUDIT_CONTINUITY, Action.CANARY_TURN)
                or (read_grant is None) != (event.action != Action.OBSERVE_AT)
                or (due_at is None) != (event.action != Action.OBSERVE_AT)):
            raise ContractError('invalid transactional experimental event')
        payload = dict(metadata or {})
        if {'event', 'due_at', 'read_grant'} & payload.keys():
            raise ContractError('experimental evidence overlaps transition fields')
        payload.update(event=asdict(event), due_at=due_at)
        if read_grant is not None:
            payload['read_grant'] = read_grant
        return self._commit(task, reduce(task, event), 'event', canonical(payload), due_at)

    def _journal(self, task, kind, payload, digest):
        self.db.execute('INSERT INTO journal VALUES(?,?,?,?,?,?,?)', (*_key(task),task.revision,kind,payload,_hash(payload),digest))

    def _insert_binding(self, task):
        b = task.binding
        self.db.execute('INSERT INTO bindings VALUES(?,?,?,?,?)', (b.binding_id,*_key(task),b.ownership_epoch,encode(b)))

    def register(self, contract: RequestContract, binding: ExecutionBinding, at: int, *, experimental_request=None):
        task = register(contract,binding,at)
        if is_experimental(task):
            if (type(experimental_request) is not dict or
                    _hash(canonical(experimental_request)) != contract.scope_digest
                    or experimental_request.get('max_turns', 1) != contract.max_attempts):
                raise ContractError('invalid experimental request binding')
            if 'continuity' in experimental_request:
                approval = experimental_request['continuity']
                foreground = experimental_request.get('foreground_expires_at')
                budget = experimental_request.get('budget_seconds')
                if (contract.scope_ref != NATIVE_WORKSPACE_SCOPE or experimental_request.get('mode') != 'native-workspace'
                        or type(budget) is not int or not 30 <= budget <= 300 or contract.max_attempts not in (1, 2)
                        or type(foreground) is not int or not at < foreground <= at + budget
                        or type(approval) is not dict
                        or approval.keys() - {'hint_reads'} != {'mode', 'task_ttl_seconds', 'quota_reads', 'canary_turns'}
                        or approval['mode'] not in ('offline-rehearsal', 'experimental-observation')
                        or type(approval['task_ttl_seconds']) is not int
                        or not budget < approval['task_ttl_seconds'] <= 8 * 86400
                        or contract.expires_at != foreground + approval['task_ttl_seconds'] - budget
                        or any(type(approval[k]) is not int or approval[k] not in (0, 1)
                               for k in ('quota_reads', 'canary_turns'))
                        or type(approval.get('hint_reads', 0)) is not int or approval.get('hint_reads', 0) not in (0, 1)
                        or approval['canary_turns'] > approval['quota_reads']
                        or approval['canary_turns'] >= contract.max_attempts):
                    raise ContractError('invalid integrated task approval')
                if approval['mode'] == 'experimental-observation' and (
                        experimental_request.get('directories')
                        or type(experimental_request.get('live_runtime')) is not dict):
                    raise ContractError('missing live continuity runtime binding')
            elif contract.max_attempts != 1:
                budget = experimental_request.get('budget_seconds')
                if (contract.max_attempts != 2 or contract.scope_ref != NATIVE_WORKSPACE_SCOPE
                        or experimental_request.get('mode') != 'native-workspace'
                        or type(budget) is not int or not 30 <= budget <= 300
                        or contract.expires_at - at > budget):
                    raise ContractError('invalid native Pilot budget')
        elif experimental_request is not None:
            raise ContractError('experimental request requires experimental binding')
        raw = encode(task)
        with self._transaction():
            previous = self._row('SELECT generation FROM tasks WHERE task_id=? ORDER BY generation DESC LIMIT 1', (contract.task_id,))
            if previous is None:
                if contract.generation != 1:
                    raise ContractError('first generation must be one')
            else:
                prior = self._load((contract.task_id,previous['generation']))
                if prior.state not in TERMINAL or contract.generation != prior.contract.generation + 1 or contract.authorization_ref == prior.contract.authorization_ref:
                    raise ContractError('new generation requires terminal predecessor and fresh grant')
            self.db.execute('INSERT INTO tasks VALUES(?,?,?,?,?)', (*_key(task),0,raw,_hash(raw)))
            self.db.execute('INSERT INTO grants VALUES(?,?,?,?)', (contract.authorization_ref,*_key(task),'request'))
            self._insert_binding(task)
            payload = {'contract': asdict(contract), 'binding': asdict(binding), 'at': at}
            if experimental_request is not None:
                payload['experimental_request'] = experimental_request
            self._journal(task,'register',canonical(payload),_hash(raw))
            return self._load(_key(task))

    def _commit(self, old, new, kind, payload, due_at=None):
        raw = encode(new)
        if new.contract != old.contract or new.revision != old.revision + 1:
            raise ContractError('invalid candidate revision or scope')
        if old.wake_ref != new.wake_ref:
            if old.wake_ref is not None:
                self.db.execute('UPDATE wakes SET retired_revision=? WHERE id=? AND retired_revision IS NULL', (new.revision,old.wake_ref))
            if new.wake_ref is not None:
                expires = self._wake_expiry(new, json.loads(payload))
                if type(due_at) is not int or not new.updated_at <= due_at < expires:
                    raise ContractError('invalid wake eligibility time')
                self.db.execute('INSERT INTO wakes VALUES(?,?,?,?,?,?,?,NULL)', (new.wake_ref,*_key(new),new.revision,new.ownership_epoch,new.binding.binding_id,due_at))
            elif due_at is not None:
                raise ContractError('unexpected wake time')
        elif due_at is not None:
            raise ContractError('unexpected wake time')
        if old.state == State.TRANSFERRING and new.state != State.TRANSFERRING:
            self.db.execute('UPDATE transfers SET status=? WHERE id=? AND status=\'prepared\'', ('bound' if kind=='bind' else 'aborted',old.last_transfer_ref))
        if self.db.execute('UPDATE tasks SET revision=?,snapshot=?,digest=? WHERE task_id=? AND generation=? AND revision=?', (new.revision,raw,_hash(raw),*_key(old),old.revision)).rowcount != 1:
            raise ContractError('revision conflict')
        self.db.execute('DELETE FROM leases WHERE task_id=? AND generation=?',_key(old))
        if new.state != State.WAITING:
            self.db.execute('DELETE FROM quota_checks WHERE task_id=? AND generation=?',_key(old))
        self._journal(new,kind,payload,_hash(raw))
        return self._load(_key(new))

    def apply(self, event: Event, *, checkpoint: PortableCheckpoint | None = None, due_at: int | None = None, capture=None):
        encode(event)
        with self._transaction():
            task = self._load((event.task_id,event.generation))
            if event.action in (Action.OBSERVE_AT, Action.RETIRE_OBSERVATION, Action.AUDIT_CONTINUITY):
                raise ContractError('read-only wake requires coordinated observation')
            if event.action == Action.CANARY_TURN:
                raise ContractError('Canary requires a separate atomic execution reservation')
            if event.action == Action.PILOT_TURN:
                latest = self._row('SELECT payload FROM journal WHERE task_id=? AND generation=? AND revision=?',
                                   (*_key(task), task.revision))
                terminal = json.loads(latest['payload']).get('event', {})
                if (terminal.get('action') != Action.TURN_ENDED.value
                        or terminal.get('attempt') != task.attempt
                        or not (terminal.get('evidence_ref') or '').startswith('native-turn:')):
                    raise ContractError('settled prior Pilot Turn required')
            if event.action == Action.TRIAL_WAKE:
                raise ContractError('trial wake requires fenced lease issuance')
            if task.checkpoint_ref is not None and event.action in (Action.WAKE,Action.LAUNCHED,Action.QUOTA_DENIED):
                if self._checkpoint(task).artifact_manifest_ref.startswith('capture:v1:'):
                    raise ContractError('captured checkpoint requires reconciliation')
            if event.action == Action.DEFER and self._host_hold(task):
                raise ContractError('host hold requires lifecycle reconciliation')
            if event.action == Action.DEFER and self._row('SELECT 1 FROM quota_checks WHERE task_id=? AND generation=?',_key(task)) is not None:
                raise ContractError('managed quota check requires coordinated deferral')
            new = reduce(task,event)
            if event.action == Action.CHECKPOINT:
                c,b = task.contract,task.binding
                if checkpoint is None or (checkpoint.task_id,checkpoint.generation,checkpoint.request_digest,checkpoint.scope_digest,checkpoint.source_binding_id,checkpoint.source_epoch,checkpoint.checkpoint_id) != (*_key(task),c.request_digest,c.scope_digest,b.binding_id,b.ownership_epoch,new.checkpoint_ref) or fingerprint(checkpoint) != new.checkpoint_digest or not task.updated_at <= checkpoint.created_at <= event.at or set(x.criterion for x in checkpoint.criteria) != set(c.criteria) or not set(checkpoint.data_classes) <= set(b.data_classes):
                    raise ContractError('checkpoint does not match task and owner')
                from .capture import CaptureEvidence, PREFIX
                if is_experimental(task) and type(capture) is not CaptureEvidence:
                    raise ContractError('experimental checkpoint requires captured evidence')
                if checkpoint.artifact_manifest_ref.startswith(PREFIX) or capture is not None:
                    if type(capture) is not CaptureEvidence or capture.source!=task or capture.captured_at!=event.at or capture.checkpoint()!=checkpoint:
                        raise ContractError('capture evidence does not match checkpoint')
                    encode(capture)
                self.db.execute('INSERT INTO checkpoints VALUES(?,?,?,?,?)', (checkpoint.checkpoint_id,*_key(task),fingerprint(checkpoint),encode(checkpoint)))
            elif checkpoint is not None or capture is not None:
                raise ContractError('unexpected checkpoint')
            if event.action == Action.WAKE:
                wake = self._row('SELECT due_at FROM wakes WHERE id=? AND retired_revision IS NULL', (event.wake_ref,))
                if wake is None or event.at < wake['due_at']:
                    raise ContractError('wake not due')
            payload={'event':asdict(event),'due_at':due_at}
            if capture is not None: payload['capture']=asdict(capture)
            return self._commit(task,new,'event',canonical(payload),due_at)

    def prepare(self, intent: TransferIntent, at: int, *, source_quiescence_ref: str, native_stop_ref: str, workspace_verified_ref: str):
        raw = encode(intent)
        with self._transaction():
            task = self._load((intent.task_id,intent.generation))
            cp = self._checkpoint(task)
            if cp.artifact_manifest_ref.startswith('capture:v1:'):
                raise ContractError('captured transfer requires future verified integration')
            receipts = dict(source_quiescence_ref=source_quiescence_ref,native_stop_ref=native_stop_ref,workspace_verified_ref=workspace_verified_ref)
            new = prepare_transfer(task,intent,cp,at,**receipts)
            self.db.execute('INSERT INTO grants VALUES(?,?,?,?)', (intent.approval_ref,*_key(task),'transfer'))
            self.db.execute('INSERT INTO transfers VALUES(?,?,?,?,?,?,\'prepared\')', (intent.transfer_id,intent.approval_ref,*_key(task),fingerprint(intent),raw))
            return self._commit(task,new,'prepare',canonical({'intent':asdict(intent),'at':at,'receipts':receipts}))

    def bind(self, task_id, generation, transfer_id, expected_revision, destination, at, *, session_receipt_ref, artifact_verified_ref, quota_ready):
        encode(destination)
        with self._transaction():
            task = self._load((task_id,generation))
            if type(expected_revision) is not int or task.revision != expected_revision or task.state != State.TRANSFERRING or transfer_id != task.last_transfer_ref:
                raise ContractError('stale or missing transfer')
            intent = self._intent(task)
            cp = self._checkpoint(task)
            if cp.artifact_manifest_ref.startswith('capture:v1:'):
                raise ContractError('captured transfer requires future verified integration')
            receipts = dict(session_receipt_ref=session_receipt_ref,artifact_verified_ref=artifact_verified_ref,quota_ready=quota_ready)
            new = bind_destination(task,intent,cp,destination,at,**receipts)
            self._insert_binding(new)
            return self._commit(task,new,'bind',canonical({'transfer_id':transfer_id,'destination':asdict(destination),'at':at,'receipts':receipts}))

    def reconcile(self, task, now, *, observation=None, root=None, explicitly_authorized=False, quota_ready=None):
        """Single transactional fake recovery path; never launches a process."""
        from .reconciliation import HostObservation, RecoveryResult, assess
        if type(task) is not Task:
            raise ContractError('invalid recovery snapshot')
        with self._transaction():
            current=self._load(_key(task))
            if current!=task:
                raise ContractError('stale recovery snapshot')
            if self._row('SELECT 1 FROM leases WHERE task_id=? AND generation=?',_key(task)) is not None:
                raise ContractError('managed lease requires fenced recovery')
            if observation is not None:
                if type(observation) is not HostObservation or observation.task_digest!=fingerprint(task) or observation.observed_at!=now:
                    raise ContractError('invalid or stale recovery observation')
                encode(observation)
            if self._row('SELECT 1 FROM quota_checks WHERE task_id=? AND generation=?',_key(task)) is not None:
                raise ContractError('managed quota check requires coordinated recovery')
            if self._host_hold(task):
                raise ContractError('host hold requires lifecycle reconciliation')
            # Reject non-synthetic lineage, including pending transfers with no binding.
            bindings=self.db.execute('SELECT payload FROM bindings WHERE task_id=? AND generation=?',_key(task)).fetchall()
            if not bindings or any(not decode(ExecutionBinding,row['payload']).provider.startswith('fake:') for row in bindings):
                raise ContractError('recovery supports simulation lineage only')
            intents=self.db.execute('SELECT payload FROM transfers WHERE task_id=? AND generation=?',_key(task)).fetchall()
            if any(not decode(TransferIntent,row['payload']).destination_provider.startswith('fake:') for row in intents):
                raise ContractError('recovery supports simulation lineage only')
            evidence=None
            if task.state in (State.WAITING,State.RESUMING):
                cp=self._checkpoint(task)
                if cp.artifact_manifest_ref.startswith('capture:v1:'):
                    evidence=self._capture(task,cp)
            wake=self._row('SELECT * FROM wakes WHERE id=? AND retired_revision IS NULL',(task.wake_ref,))
            plan=assess(task,evidence,wake,observation,now,root=root,
                        explicitly_authorized=explicitly_authorized,quota_ready=quota_ready)
            if plan.action is None:
                return plan
            fields={}
            if plan.action==Action.WAKE:
                fields=dict(wake_ref=task.wake_ref,quota_ready=True)
            elif plan.action==Action.LAUNCHED:
                fields=dict(evidence_ref='reconciled:'+observation.launch_digest)
            event=Event(*_key(task),task.revision,task.attempt,plan.action,now,
                        task.binding.binding_id if task.binding else None,task.ownership_epoch,
                        binding=task.binding,**fields)
            new=reduce(task,event)
            payload=canonical({'event':asdict(event),'due_at':None,'recovery_reason':plan.reason,
                               'host_observation':asdict(observation) if observation is not None else None})
            return RecoveryResult(self._commit(task,new,'event',payload),plan.reason,plan.action)

    def pending_wake(self, task_id, generation, *, at=None):
        with self._transaction(False):
            task = self._load((task_id,generation))
            if (at is not None and is_experimental(task) and task.wake_ref
                    and not task.updated_at <= at < self._read_grant(task)['expires_at']):
                return None
            row = self._row('SELECT * FROM wakes WHERE id=? AND retired_revision IS NULL',(task.wake_ref,))
            return dict(row) if row is not None else None

    def journal_entries(self, task):
        """Verify the journal through the supplied snapshot revision."""
        rows = list(self.db.execute('SELECT * FROM journal WHERE task_id=? AND generation=? ORDER BY revision',_key(task)))
        if len(rows) != task.revision + 1 or any(row['revision'] != i or _hash(row['payload']) != row['payload_digest'] for i,row in enumerate(rows)):
            raise ContractError('corrupt journal history')
        return tuple(dict(row) for row in rows)

    _history = journal_entries

    def history(self, task_id, generation):
        with self._transaction(False):
            return self._history(self._load((task_id, generation)))

    def inspect_simulation(self, task_id, generation):
        """Consistent snapshot for the offline operator; reject non-fake lineage."""
        with self._transaction(False):
            task = self._load((task_id, generation))
            key = _key(task)
            bindings = tuple(decode(ExecutionBinding, row['payload']) for row in self.db.execute(
                'SELECT payload FROM bindings WHERE task_id=? AND generation=? ORDER BY epoch', key))
            intents = tuple(decode(TransferIntent, row['payload']) for row in self.db.execute(
                'SELECT payload FROM transfers WHERE task_id=? AND generation=?', key))
            def fake(name):
                return name.startswith('fake:') and bool(name[5:].strip())
            if not bindings or any(not fake(b.provider) for b in bindings) or any(not fake(i.destination_provider) for i in intents):
                raise ContractError('operator supports simulation lineage only')
            wake = self._row('SELECT due_at FROM wakes WHERE id=? AND retired_revision IS NULL', (task.wake_ref,))
            return task, wake['due_at'] if wake is not None else None, self._history(task)
