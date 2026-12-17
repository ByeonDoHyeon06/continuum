"""Preview Ubuntu user timers and claim synthetic SQLite wakes without dispatch."""

import argparse
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import sys
import time

from .lease import LeaseCoordinator
from .lifecycle import ContractError
from .portability import fingerprint
from .scheduler import PullScheduler
from .store import OfflineTaskStore

SECOND = 10**9
MAX_CLOCK_DRIFT = 5 * SECOND


@dataclass(frozen=True)
class ClockStamp:
    boot: str
    wall_ns: int
    boottime_ns: int

    def __post_init__(self):
        if not isinstance(self.boot, str) or re.fullmatch('[a-f0-9]{32}', self.boot) is None:
            raise ContractError('invalid boot witness')
        if any(type(v) is not int or not 0 <= v < 2**63 for v in (self.wall_ns, self.boottime_ns)):
            raise ContractError('invalid clock witness')

    @property
    def now(self):
        return self.wall_ns // SECOND

    @classmethod
    def read(cls):
        if sys.platform != 'linux' or not hasattr(time, 'CLOCK_BOOTTIME'):
            raise ContractError('Linux suspend-aware clock required')
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-', '')
        return cls(boot, time.time_ns(), time.clock_gettime_ns(time.CLOCK_BOOTTIME))

    def comparable(self, current):
        wall_delta = current.wall_ns - self.wall_ns
        elapsed = current.boottime_ns - self.boottime_ns
        return (current.boot == self.boot and wall_delta >= 0 and elapsed >= 0
                and abs(wall_delta - elapsed) <= MAX_CLOCK_DRIFT)


@dataclass(frozen=True)
class Unit:
    name: str
    content: str


def unit_id(ticket):
    return fingerprint(ticket)


def _literal(value):
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ContractError('unsafe systemd argument')
    return value.replace('%', '%%')


def _argument(value):
    value = _literal(str(value)).replace('\\', '\\\\').replace('"', '\\"').replace('$', '$$')
    return '"' + value + '"'


def _calendar(due):
    try:
        date = datetime.fromtimestamp(due, timezone.utc)
    except (ValueError, OverflowError, OSError) as exc:
        raise ContractError('timestamp outside systemd calendar range') from exc
    return date.strftime('%Y-%m-%d %H:%M:%S UTC')


class SystemdWake:
    def __init__(self, store, *, observation_only=False):
        self.observation_only = observation_only
        self.scheduler = PullScheduler(store, observation_only=observation_only)
        self.leases = LeaseCoordinator(store, observation_only=observation_only)
        self.store = store

    def observation_ticket(self, task, now):
        """Project one already loaded task in the read-only scheduling lane."""
        if not self.observation_only:
            raise ContractError('observation ticket requires read-only scheduling lane')
        return self.scheduler._entry(task, now)[0]

    def holds_observation_lease(self, task, ticket, lease, now):
        """Check the exact lease under the caller's task-store transaction."""
        return (self.observation_ticket(task, now) == ticket
                and lease is not None and lease.ticket == ticket and lease.acquired_at <= now < lease.expires_at
                and self.leases._get((ticket.task_id, ticket.generation)) == lease)

    def units(self, stamp, database, executable, directory, *, fixture=None):
        """Return a complete disposable projection. This does not install units."""
        database, executable, directory = (path.absolute() for path in (database, executable, directory))
        if self.observation_only != (fixture is not None):
            raise ContractError('observation projection requires the offline fixture transport')
        workdir = _literal(str(directory))
        units = []
        for ticket in self.scheduler.snapshot(stamp.now).tickets:
            key = unit_id(ticket)
            projected = stamp
            module = 'continuum.systemd_wake'
            extra = ()
            purpose = 'synthetic'
            if self.observation_only:
                task = self.store.get(ticket.task_id, ticket.generation)
                if (task.revision, task.wake_ref) != (ticket.revision, ticket.wake_id):
                    continue
                projected = ClockStamp(**self.store._read_grant(task)['clock'])
                if not projected.comparable(stamp):
                    continue
                module = 'experiments.live.native_observation'
                extra = ('--fixture', fixture.absolute())
                purpose = 'read-only fixture'
            name = ('continuum-observe-' if self.observation_only else 'continuum-wake-') + key
            argv = (executable, '-m', module, '--db', database, *extra,
                    'callback', key, projected.boot, projected.wall_ns, projected.boottime_ns)
            command = ' '.join(_argument(value) for value in argv)
            calendar = ('OnActiveSec=1s' if ticket.due_at <= stamp.now
                        else 'OnCalendar=' + _calendar(ticket.due_at) + '\nPersistent=true')
            units.extend((
                Unit(name + '.service', f'[Unit]\nDescription=Claim a {purpose} Continuum wake\n'
                     '[Service]\nType=oneshot\n' +
                     ('TimeoutStartSec=30s\n' if self.observation_only else '') +
                     f'WorkingDirectory={workdir}\nExecStart={command}\n'),
                Unit(name + '.timer', f'[Unit]\nDescription=Notify Continuum of a {purpose} wake\n'
                     '[Timer]\n' + calendar + '\nAccuracySec=1s\nOnClockChange=true\n'
                     f'Unit={name}.service\n[Install]\nWantedBy=timers.target\n'),
            ))
        return tuple(units)

    def due_ticket(self, identifier, projected, current):
        """Validate a callback without reserving or issuing its task."""
        if not isinstance(identifier, str) or re.fullmatch('[a-f0-9]{64}', identifier) is None:
            raise ContractError('invalid wake identifier')
        if not projected.comparable(current):
            return None, 'clock-revalidation-required'
        now = current.now
        ticket = next((entry for entry in self.scheduler.snapshot(now).due
                       if unit_id(entry) == identifier), None)
        if ticket is None:
            return None, 'wake-unavailable'
        elapsed = current.boottime_ns - projected.boottime_ns
        if self.observation_only:
            task = self.store.get(ticket.task_id, ticket.generation)
            if (task.revision, task.wake_ref) != (ticket.revision, ticket.wake_id):
                return None, 'wake-unavailable'
            if projected != ClockStamp(**self.store._read_grant(task)['clock']):
                return None, 'clock-revalidation-required'
        if elapsed < ticket.due_at * SECOND - projected.wall_ns:
            return None, 'wake-not-yet-due'
        return ticket, None

    def claim(self, identifier, projected, current):
        """Claim a current due wake without authorizing a model command."""
        _, reason = self.claim_lease(identifier, projected, current)
        return reason

    def claim_lease(self, identifier, projected, current):
        """Return the exact lease so a separate observer can fence its read."""
        ticket, reason = self.due_ticket(identifier, projected, current)
        if ticket is None:
            return None, reason
        now = current.now
        key = ticket.task_id, ticket.generation
        with self.store._transaction():
            task = self.store._load(key)
            fresh, _ = self.scheduler._entry(task, now)
            if ticket != fresh:
                return None, 'wake-unavailable'
            if self.store._row('SELECT 1 FROM quota_checks WHERE task_id=? AND generation=?', key):
                return None, 'managed-probe'
            # Only explicit reconciliation may retire a previously claimed wake,
            # even when this non-dispatching callback's short lease has expired.
            if self.leases._get(key) is not None:
                return None, 'wake-already-claimed'
            lease = self.leases._claim(ticket, now, 30)
            if lease is None:
                return None, 'lease-unavailable'
            return lease, 'read-lease-claimed' if self.observation_only else 'synthetic-lease-claimed'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('preview')
    callback = commands.add_parser('callback')
    callback.add_argument('identifier')
    callback.add_argument('boot')
    callback.add_argument('wall_ns', type=int)
    callback.add_argument('boottime_ns', type=int)
    args = parser.parse_args(argv)
    try:
        with closing(OfflineTaskStore(args.db, existing_only=True)) as store:
            adapter = SystemdWake(store)
            current = ClockStamp.read()
            if args.action == 'preview':
                units = adapter.units(current, args.db, Path(sys.executable), Path.cwd())
                output = {'mode': 'synthetic-preview', 'units': [asdict(unit) for unit in units]}
            else:
                projected = ClockStamp(args.boot, args.wall_ns, args.boottime_ns)
                output = {'mode': 'synthetic-callback', 'result': adapter.claim(args.identifier, projected, current)}
    except (ContractError, OSError, sqlite3.Error):
        print(json.dumps({'mode': 'synthetic', 'result': 'state-or-clock-unavailable'}))
        return 1
    print(json.dumps(output))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
