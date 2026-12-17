"""Read-only live handoff for a parked Native Runtime task."""

import argparse
import asyncio
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from continuum.codec import canonical
from continuum.codex_telemetry import ProbeError
from continuum.lifecycle import Action, ContractError
from continuum.portability import fingerprint
from continuum.quota_observer import ShadowObserver
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import ClockStamp, SystemdWake, _calendar, unit_id
from .advisory import observe
from .protocol import CODEX_VERSION, authority_ref, native_auth
from .protocol import TrialError, verify_profile_unchanged
from .experimental_runtime import key, timestamp
from .native_observation import (
    INVALID_WINDOWS, RECENT_SECONDS, RESET_EXPIRY_SECONDS, TIMER_REGISTRATION_FAILED,
    ObservationWake, record_observation, verified_limit_checkpoint, continuity_events, require_contract, retire_read, advisory_verdict,
)

MODULE = 'continuum.runtime.native_live_continuity'
SERVICE_ENV = {'PATH': os.defpath, 'LANG': 'C'}
SOURCE = Path(__file__).resolve().parents[2]
ERRORS = (ContractError, OSError, ValueError, TypeError, KeyError, sqlite3.Error,
          ProbeError, TrialError, subprocess.SubprocessError, TimeoutError)


def seal_live_runtime(run, account, binary, credential, profile):
    binary, auth = Path(binary).resolve(strict=True), native_auth()
    pin = {'binary': str(binary), 'binary_identity': authority_ref(binary), 'auth': str(auth),
           'credential': credential, 'profile': profile, 'scratch': run.scratch.name}
    verify_runtime(pin, run.root)
    with closing(ShadowObserver(run.root / 'advisory.db')) as observer:
        scope = observer.advisory_scope(account, credential)
        if scope is not None:
            pin['account'], pin['authority'] = scope[0].account_ref, scope[1]
    # Lack of an independent account witness disables the read path while
    # preserving the explicitly approved foreground task.
    run.options['live_runtime'] = pin


def verify_runtime(pin, root):
    binary, auth = Path(pin['binary']), Path(pin['auth'])
    require_contract(os.getuid() != 0 and binary.is_absolute() and binary.resolve() == binary
             and os.access(binary, os.X_OK) and auth.is_absolute() and auth.is_file()
             and auth.resolve() == auth and authority_ref(binary) == pin['binary_identity']
             and authority_ref(auth) == pin['credential']
             and all(shutil.which(tool, path=os.defpath) for tool in ('unshare', 'sh', 'mount')),
             'live-continuity-runtime-changed')
    require_contract(subprocess.check_output([str(binary), '--version'], env=SERVICE_ENV, cwd=SOURCE,
                                     text=True, timeout=4).strip() == CODEX_VERSION, 'live-continuity-version-changed')
    verify_profile_unchanged(root / 'codex-home', pin['profile'])
    return str(binary), auth


def sealed_runtime(task, record, shadow):
    root = Path(record['session_root'])
    pin = record.get('live_runtime', {})
    require_contract(record.get('continuity', {}).get('mode') == 'experimental-observation'
             and pin.get('credential') == task.binding.account_ref and pin.get('account')
             and pin.get('authority') and shadow == root / 'advisory.db' and shadow.is_file()
             and not shadow.is_symlink() and root.resolve() == root
             and root.parent == Path(record['database']).parent,
             'live-continuity-account-or-runtime-unverified')
    return pin, root


def matches_account(state, pin):
    return (state.account_advisory and state.scope.account_ref == pin['account']
            and state.session_ref == pin['authority'] and state.ticket is None)


def _live_hint(state, now):
    if (state.received_at is None or not 0 <= now - state.received_at <= RECENT_SECONDS
            or state.ticket is not None or INVALID_WINDOWS.intersection(state.issues)):
        return None
    full = [window.reset_hint_at for window in state.windows if window.used_percent == 100]
    # The verified Thread has already hit a provider limit. A full account
    # window is just a calendar hint and need not identify that Thread's meter.
    return max(full) if full and all(hint is not None and hint > now for hint in full) else None


async def _read_once(observer, state, pin, binary, auth, root, expires_at):
    now = timestamp()
    require_contract(now + 5 < expires_at and observer.snapshot(now) == state, 'live-advisory-read-revoked')
    with TemporaryDirectory(prefix='advisory-', dir=root) as scratch:
        await observe(binary, auth, Path(scratch), observer,
                      monotonic() + min(23, expires_at - now - 4), {},
                      expected_account=pin['account'], expected_credential=pin['credential'],
                      observation_generation=pin['credential'], expires_at=expires_at)
    now = timestamp()
    sample = observer.snapshot(now)
    require_contract(now < expires_at and matches_account(sample, pin) and sample.received_at is not None
             and sample.received_at != state.received_at, 'live-advisory-receipt-unverified')
    return sample


class LiveObservation(ObservationWake):
    def __init__(self, run):
        super().__init__(run.root / 'advisory.db', ClockStamp.read())
        self.store = run.store

    def _prepare(self, task, record, observer, now):
        require_contract(record['continuity']['quota_reads'] == 1, 'live-scheduled-read-not-approved')
        pin, _ = sealed_runtime(task, record, self.shadow)
        state = observer.snapshot(now)
        require_contract(matches_account(state, pin), 'live-advisory-account-unverified')
        return state

    def _hint(self, state, now):
        return _live_hint(state, now)

    def _deadline(self, task, reset):
        return min(task.contract.expires_at, reset + RESET_EXPIRY_SECONDS)

    def _grant_fields(self, task, reset):
        return {'live_advisory': True, 'request': task.contract.scope_digest, 'reset_hint': reset}

    async def schedule(self, parked):
        store, now = self.store, self.stamp.now
        with store.transaction(), closing(ShadowObserver(self.shadow)) as observer:
            task = store.task_in_transaction(*key(parked))
            require_contract(task == parked and now < task.contract.expires_at and not task.wake_ref,
                     'live-advisory-authorization-stale')
            record = verified_limit_checkpoint(store, task)
            pin, root = sealed_runtime(task, record, self.shadow)
            state = observer.snapshot(now)
            require_contract(state.scope is None or matches_account(state, pin), 'live-advisory-scope-changed')
            needs_hint = _live_hint(state, now) is None
            allow_hint = record['continuity'].get('hint_reads') == 1
            if needs_hint and allow_hint:
                require_contract(all(event.get('action') != Action.OBSERVE_AT.value
                             and event.get('evidence_ref') != 'live-continuity:hint-read-consumed'
                             for event in continuity_events(store, task)), 'live-hint-read-already-closed')
                binary, auth = verify_runtime(pin, root)
                task = record_observation(store, task, now, 'hint-read-consumed', live=True)
        if needs_hint and allow_hint:
            return await self._finish_hint(task, state, pin, binary, auth, root)
        return self._finish_schedule(task, pin, root, record)

    async def _finish_hint(self, task, state, pin, binary, auth, root):
        with self.store.transaction(), closing(ShadowObserver(self.shadow)) as observer:
            require_contract(self.store.task_in_transaction(*key(task)) == task, 'live-hint-read-revoked')
            try:
                sample = await _read_once(observer, state, pin, binary, auth, root, task.contract.expires_at)
            except ERRORS:
                return record_observation(self.store, task, timestamp(), 'hint-read-unverified', live=True)
            now = timestamp()
            task = record_observation(self.store, task, now, 'hint-observed' if _live_hint(sample, now) else 'hint-unverified',
                          live=True)
        if _live_hint(sample, now) is None:
            return task
        return self._finish_schedule(task, pin, root, verified_limit_checkpoint(self.store, task))

    def _finish_schedule(self, task, pin, root, record):
        if record['continuity']['quota_reads'] != 1:
            return task
        verify_runtime(pin, root)
        self.stamp = ClockStamp.read()
        booked = self._schedule(self.store, task)
        try:
            _register(self.store, booked, self.stamp, Path(record['database']))
        except ERRORS:
            with self.store.transaction():
                if self.store.task_in_transaction(*key(booked)) == booked:
                    retire_read(self.store, booked, timestamp(), TIMER_REGISTRATION_FAILED)
            raise
        return booked


def _unit(ticket):
    return 'continuum-advisory-' + unit_id(ticket)


def _systemd_command(ticket, stamp, database):
    return ['systemd-run', '--user', '--quiet', '--collect', '--expand-environment=no', '--unit=' + _unit(ticket),
            '--on-calendar=' + _calendar(ticket.due_at), '--timer-property=AccuracySec=1s',
            '--timer-property=RemainAfterElapse=no', '--setenv=PATH=' + SERVICE_ENV['PATH'],
            '--setenv=LANG=C', '--property=Type=oneshot', '--property=TimeoutStartSec=29s',
            '--property=TimeoutStopSec=1s', '--property=KillMode=control-group',
            '--property=WorkingDirectory=' + str(SOURCE), '/usr/bin/env', '-i',
            'PATH=' + SERVICE_ENV['PATH'], 'LANG=C', str(Path(sys.executable).absolute()),
            '-m', MODULE, 'callback', str(database), unit_id(ticket), stamp.boot,
            str(stamp.wall_ns), str(stamp.boottime_ns)]


def _register(store, booked, stamp, database):
    with store.transaction():
        require_contract(store.task_in_transaction(*key(booked)) == booked, 'live-advisory-timer-registration-revoked')
        ticket = SystemdWake(store, observation_only=True).observation_ticket(booked, timestamp())
        require_contract(ticket is not None and timestamp() + 8 < ticket.due_at, 'live-advisory-timer-outside-window')
        try:
            subprocess.run(_systemd_command(ticket, stamp, database), check=True, timeout=6,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            stop_timer(ticket)
            raise


def stop_timer(ticket):
    # SQLite is already revoked or a registration failed. An orphaned unit
    # cannot read and is collected after firing even if systemctl is unavailable.
    try:
        subprocess.run(['systemctl', '--user', 'stop', _unit(ticket) + '.timer', _unit(ticket) + '.service'],
                       timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def _retire_expired(store, host, identifier, projected, current):
    # Reconstruct the exact original projection for cleanup only. Clock drift,
    # expiry or reboot can never grant the old callback permission to read.
    ticket = next((item for item in host.scheduler.snapshot(projected.now).tickets
                   if unit_id(item) == identifier and current.now >= item.expires_at), None)
    if ticket is None:
        return None
    with store.transaction():
        task = store.task_in_transaction(ticket.task_id, ticket.generation)
        if host.observation_ticket(task, projected.now) != ticket:
            return None
        grant = store.observation_grant(task)
        if grant.get('live_advisory') is not True or ClockStamp(**grant['clock']) != projected:
            return None
        retired = retire_read(store, task, current.now, 'live-advisory-read-expired')
        record_observation(store, retired, current.now, 'advisory-read-expired', live=True)
        return 'live-advisory-read-expired'


def reset_observed(previous, sample):
    """Require a rollover of every previously full window plus room in the reported windows."""
    full = {window.key for window in previous.windows if window.used_percent == 100}
    rolled = {window.key for window in sample.windows if window.rollover_at == sample.received_at}
    return (sample.received_at is not None and bool(full) and full <= rolled
            and all(window.used_percent < 100 for window in sample.windows)
            and not INVALID_WINDOWS.intersection(sample.issues))


def callback(database, identifier, projected, current):
    with closing(OfflineTaskStore(database, existing_only=True)) as store:
        host = SystemdWake(store, observation_only=True)
        ticket, reason = host.due_ticket(identifier, projected, current)
        if ticket is None:
            return _retire_expired(store, host, identifier, projected, current) or reason
        task = store.get(ticket.task_id, ticket.generation)
        if task.revision != ticket.revision or store.observation_grant(task).get('live_advisory') is not True:
            return 'live-advisory-wake-unverified'
        lease, reason = host.claim_lease(identifier, projected, current)
        if lease is None:
            return reason
        with store.transaction():
            task = store.task_in_transaction(*key(task))
            if not host.holds_observation_lease(task, ticket, lease, timestamp()):
                return 'live-advisory-read-revoked'
            grant = store.observation_grant(task)
            try:
                record = verified_limit_checkpoint(store, task)
                shadow = Path(grant['shadow'])
                pin, root = sealed_runtime(task, record, shadow)
                require_contract(grant['request'] == task.contract.scope_digest and record['continuity']['quota_reads'] == 1
                         and database == Path(record['database']) and os.environ.get('PATH') == os.defpath,
                         'live-advisory-wake-unverified')
                binary, auth = verify_runtime(pin, root)
            except ERRORS:
                retire_read(store, task, timestamp(), 'live-advisory-read-preflight-failed')
                return 'live-advisory-read-preflight-failed'
            consumed = retire_read(store, task, timestamp(), 'live-advisory-read-consumed')
        with store.transaction(), closing(ShadowObserver(shadow)) as observer:
            if store.task_in_transaction(*key(consumed)) != consumed:
                return 'live-advisory-read-revoked'
            now = timestamp()
            state = observer.snapshot(now)
            try:
                require_contract(matches_account(state, pin) and fingerprint(state) == grant['sample']
                         and grant['reset_hint'] < now, 'live-advisory-pre-reset-or-sample-changed')
                sample = asyncio.run(_read_once(observer, state, pin, binary, auth, root, grant['expires_at']))
                now = timestamp()
                verdict = advisory_verdict(observer.view(now), verified=True)
                record_observation(store, consumed, now, verdict, live=True, read_fingerprint=fingerprint(sample),
                       checkpoint=consumed.checkpoint_digest, wake=ticket.wake_id, reset_hint=grant['reset_hint'],
                       read_expires_at=grant['expires_at'], reset_observed=reset_observed(state, sample))
            except ERRORS:
                verdict = 'advisory-read-unverified'
                record_observation(store, consumed, timestamp(), verdict, live=True)
    if verdict == 'advisory-observed':
        # Only the committed receipt and exact booking cross process boundaries.
        # No read lease, connection or provider object is shared with the worker.
        from .native_canary import handoff_approved
        handoff_approved(database, ticket.task_id, ticket.generation, ticket.revision)
    return verdict


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('callback',))
    parser.add_argument('database', type=Path)
    parser.add_argument('identifier')
    parser.add_argument('boot')
    parser.add_argument('wall', type=int)
    parser.add_argument('boottime', type=int)
    args = parser.parse_args(argv)
    try:
        result = callback(args.database, args.identifier, ClockStamp(args.boot, args.wall, args.boottime),
                          ClockStamp.read())
    except ERRORS:
        result = 'live-advisory-state-unavailable'
    print(json.dumps({'result': result, 'model_turns': 0}))


if __name__ == '__main__':
    main()
