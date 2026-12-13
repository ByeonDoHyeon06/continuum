"""Private, durable Codex shadow observations. No execution or timer adapter."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
import hmac
import secrets
import sqlite3

from .codec import canonical, decode, encode
from .codex_telemetry import MAX_BUCKETS, inspect
from .lifecycle import ContractError
from .store import _hash, _private_file
from .usage import QuotaScope, ref, timestamp

APP_ID = 0x43515348
DURATIONS = frozenset((300, 10080))
MIN_SPACING = 10
READ_LIFETIME = 20


@dataclass(frozen=True)
class ObservedWindow:
    meter: str
    slot: str
    duration_minutes: int
    used_percent: int
    reset_hint_at: int | None
    rollover_at: int | None

    def __post_init__(self):
        if (len(self.meter) != 64 or self.slot not in ('primary', 'secondary')
                or self.duration_minutes not in DURATIONS or not 0 <= self.used_percent <= 100):
            raise ContractError('invalid shadow window')

    @property
    def key(self):
        return self.meter, self.slot, self.duration_minutes


@dataclass(frozen=True)
class EventWatermark:
    meter: str
    signature: str


@dataclass(frozen=True)
class ReadTicket:
    id: str
    at: int


@dataclass(frozen=True)
class ShadowState:
    at: int
    scope: QuotaScope | None = None
    session_ref: str | None = None
    last_poll_at: int | None = None
    pending_at: int | None = None
    ticket: ReadTicket | None = None
    received_at: int | None = None
    permission: bool | None = None
    windows: tuple[ObservedWindow, ...] = ()
    events: tuple[EventWatermark, ...] = ()
    issues: tuple[str, ...] = ()


class ShadowObserver:
    """One local owner-only journal. Connect it only to a read-only transport."""
    def __init__(self, path):
        path = _private_file(path)
        self.db = sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, isolation_level=None)
        try:
            with self._transaction():
                app = self.db.execute('PRAGMA application_id').fetchone()[0]
                if app == 0 and not self.db.execute('SELECT name FROM sqlite_master LIMIT 1').fetchone():
                    self.db.execute(f'PRAGMA application_id={APP_ID}')
                    self.db.execute('CREATE TABLE snapshot (id INTEGER PRIMARY KEY CHECK(id=1), '
                                    'secret BLOB NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL)')
                    raw = encode(ShadowState(0))
                    self.db.execute('INSERT INTO snapshot VALUES (1,?,?,?)',
                                    (secrets.token_bytes(32), raw, _hash(raw)))
                elif app != APP_ID:
                    raise ContractError('foreign shadow database')
                self.secret = self.db.execute('SELECT secret FROM snapshot WHERE id=1').fetchone()[0]
                if type(self.secret) is not bytes or len(self.secret) != 32:
                    raise ContractError('invalid shadow key')
                self._load()
        except (sqlite3.Error, ContractError, TypeError):
            self.db.close()
            raise

    def close(self):
        self.db.close()

    @contextmanager
    def _transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
        except BaseException:
            self.db.rollback()
            raise
        else:
            self.db.commit()

    def _load(self, now=None):
        row = self.db.execute('SELECT payload,digest FROM snapshot WHERE id=1').fetchone()
        if row is None or _hash(row[0]) != row[1]:
            raise ContractError('corrupt shadow state')
        state = decode(ShadowState, row[0])
        if now is not None:
            timestamp(now)
            if now < state.at:
                raise ContractError('regressed shadow clock')
        return state

    def _save(self, state):
        value = encode(state)
        self.db.execute('UPDATE snapshot SET payload=?,digest=? WHERE id=1', (value, _hash(value)))

    def _alias(self, namespace, value):
        ref(value)
        return hmac.digest(self.secret, canonical([namespace, value]).encode(), 'sha256').hex()

    def _scope(self, account, model, session):
        return (QuotaScope('codex', self._alias('account', account), self._alias('model', model),
                           'account/rateLimits/read'),
                self._alias('session', session))

    def bind(self, account, model, session, now):
        """Call only with locally known identities. Scope asserts routing, not applicability."""
        scope, session_ref = self._scope(account, model, session)
        with self._transaction():
            state = self._load(now)
            if (state.scope, state.session_ref) != (scope, session_ref):
                self._save(ShadowState(now, scope, session_ref, state.last_poll_at, pending_at=now))

    def matches_labels(self, model, session, now):
        state = self._load(now)
        return (state.scope is not None and state.scope.model_ref == self._alias('model', model)
                and state.session_ref == self._alias('session', session))

    def invalidate(self, now):
        with self._transaction():
            state = self._load(now)
            self._save(ShadowState(now, last_poll_at=state.last_poll_at, issues=('scope-invalidated',)))

    def request(self, now):
        with self._transaction():
            state = self._load(now)
            if state.scope is not None and state.pending_at is None:
                self._save(replace(state, at=now, pending_at=now))

    def rate_event(self, event, now):
        """A sparse notification only marks the scoped observation dirty."""
        with self._transaction():
            state = self._load(now)
            if state.scope is None:
                return False
            raw = event.get('rateLimits') if type(event) is dict else None
            meter = raw.get('limitId') if type(raw) is dict else None
            if type(meter) is not str or not meter.strip() or len(meter) > 256:
                meter = 'unknown-sparse-meter'
            parsed = inspect({'rateLimits': raw}, now)
            snapshot = [(w['window'], w['remaining'], w['duration_minutes'], w['reset_at']) for w in parsed['windows']]
            key = self._alias('meter', meter)
            # Local elapsed-time interpretation is not a change in event content.
            issues = [issue for issue in parsed['issues'] if issue != 'reset-elapsed']
            update = EventWatermark(key, _hash(canonical([snapshot, issues])))
            previous = next((e for e in state.events if e.meter == key), None)
            if previous == update or previous is None and len(state.events) >= MAX_BUCKETS:
                return False
            events = tuple(e for e in state.events if e.meter != key) + (update,)
            pending = state.pending_at if state.pending_at is not None else now
            self._save(replace(state, at=now, events=events, pending_at=pending))
            return True

    @staticmethod
    def _due(state):
        if state.scope is None:
            return None
        hints = [w.reset_hint_at for w in state.windows if w.reset_hint_at is not None
                 and (state.last_poll_at is None or w.reset_hint_at > state.last_poll_at)]
        if state.pending_at is not None:
            hints.append(state.pending_at)
        if not hints:
            return None
        due = min(hints)
        if state.last_poll_at is not None:
            due = max(due, state.last_poll_at + MIN_SPACING)
        return max(due, state.ticket.at + READ_LIFETIME) if state.ticket else due

    def read_cooldown(self, now):
        state = self._load(now)
        return 0 if state.last_poll_at is None else max(0, state.last_poll_at + MIN_SPACING - now)

    def claim(self, now, *, discover=False, expected=None):
        with self._transaction():
            state = self._load(now)
            if expected is not None and state != expected:
                return None
            due = self._due(state)
            if discover:
                # Each explicit watch connection may take a single initial read
                # to learn whether it still has the same authenticated scope.
                due = max(state.last_poll_at + MIN_SPACING if state.last_poll_at is not None else now,
                          state.ticket.at + READ_LIFETIME if state.ticket else now)
            if due is None or now < due:
                return None
            ticket = ReadTicket(secrets.token_hex(16), now)
            self._save(replace(state, at=now, ticket=ticket, pending_at=None, last_poll_at=now))
            return ticket

    def ingest(self, ticket, result, now, *, discovery_scope=None):
        with self._transaction():
            state = self._load(now)
            if state.ticket is None or state.ticket != ticket or now >= ticket.at + READ_LIFETIME:
                return False
            account = result.get('accountId') if type(result) is dict else None
            if type(account) is not str or not account.strip() or len(account) > 256:
                self._save(ShadowState(now, last_poll_at=state.last_poll_at, issues=('account-identifier-unknown',)))
                return False
            if discovery_scope is not None:
                scope, session_ref = self._scope(account, *discovery_scope)
                if (state.scope, state.session_ref) != (scope, session_ref):
                    state = ShadowState(now, scope, session_ref, state.last_poll_at)
            if state.scope is None or self._alias('account', account) != state.scope.account_ref:
                self._save(ShadowState(now, last_poll_at=state.last_poll_at, issues=('account-mismatch',)))
                return False
            result = inspect(result, now, meter_alias=lambda key: self._alias('meter', key))
            prior = {window.key: window for window in state.windows}
            windows = []
            for w in result['windows']:
                if w['duration_minutes'] not in DURATIONS or len(w['bucket']) != 64:
                    continue
                sample = ObservedWindow(w['bucket'], w['window'], w['duration_minutes'],
                                        100 - w['remaining'], w['reset_at'], None)
                old = prior.get(sample.key)
                if old is not None and old.reset_hint_at is not None and sample.reset_hint_at is not None:
                    if sample.reset_hint_at == old.reset_hint_at:
                        sample = replace(sample, rollover_at=old.rollover_at)
                    elif (state.received_at < old.reset_hint_at <= now
                          and sample.reset_hint_at > max(old.reset_hint_at, now)
                          and sample.used_percent < old.used_percent):
                        sample = replace(sample, rollover_at=now)
                windows.append(sample)
            self._save(replace(state, at=now, ticket=None, received_at=now, windows=tuple(windows),
                               permission=result['ordinary_usage_allowed'], issues=tuple(result['issues'])))
            return True

    def fail(self, ticket, now):
        with self._transaction():
            state = self._load(now)
            if isinstance(ticket, ReadTicket) and state.ticket == ticket:
                self._save(replace(state, at=now, ticket=None, received_at=None, permission=None, windows=(),
                                   issues=('read-failed',)))

    def view(self, now):
        state = self._load(now)
        windows = []
        for window in state.windows:
            if window.reset_hint_at is None:
                status = 'hint-unknown'
            elif window.reset_hint_at <= now:
                status = 'hint-elapsed'
            elif window.rollover_at is not None:
                status = 'rollover-observed'
            elif window.used_percent == 100:
                status = 'displayed-full'
            else:
                status = 'hint-pending'
            # Publish shape and categorical evidence only. Exact hints and usage
            # remain in the opt-in, owner-only local database.
            windows.append({'meter': window.meter, 'slot': window.slot, 'duration_minutes': window.duration_minutes,
                            'status': status, 'displayed_full': window.used_percent == 100})
        due = self._due(state)
        return {'mode': 'shadow', 'support': 'unknown', 'coverage_complete': False,
                'eligible_to_resume': None, 'provider_measured_at': None, 'provider_precision': None,
                'dirty': state.pending_at is not None or state.ticket is not None,
                'read_due_in_seconds': None if due is None else max(0, due - now),
                'ordinary_usage_allowed': state.permission, 'windows': windows, 'issues': state.issues}
