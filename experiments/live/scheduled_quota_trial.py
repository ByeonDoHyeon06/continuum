"""Verify one separately approved systemd callback with one Shadow quota read."""

import argparse
import asyncio
from contextlib import closing
import json
import os
from pathlib import Path
import resource
import secrets
import signal
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, monotonic_ns, sleep, time_ns
from types import SimpleNamespace

from continuum.codex_telemetry import ProbeError
from continuum.lease import LeaseCoordinator
from continuum.lifecycle import ContractError
from continuum.quota_observer import ShadowObserver
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import ClockStamp, SECOND, SystemdWake, _calendar, unit_id
from experiments.live.controller_restart_live import CODEX_VERSION, native_auth, native_binary
from experiments.live.execution_control_trial import TrialError
from experiments.live.quota_watch import observe
from experiments.live.systemd_wake_trial import (
    ROOT, clean_units, duration, execute, require, seed, stop_tasks, systemctl, unit_absent, wait_rows,
)

MODULE = 'experiments.live.scheduled_quota_trial'
ERRORS = (ProbeError, TrialError, ContractError, OSError, sqlite3.Error, subprocess.SubprocessError,
          RuntimeError, ValueError, KeyboardInterrupt)


def callback(root, token, projected):
    entry_wall, entry_mono = time_ns(), monotonic_ns()
    deadline = monotonic() + 25
    row = {'result': 'failed', 'attempts': [], 'quota_rpc_attempts': 0}
    try:
        with closing(OfflineTaskStore(root / 'tasks.db', existing_only=True)) as store:
            current = ClockStamp.read()
            adapter = SystemdWake(store)
            ticket, disposition = adapter.due_ticket(token, projected, current)
            require(ticket is not None, disposition)
            row['result'] = adapter.claim(token, projected, current)
            row['controller_seconds'] = (monotonic_ns() - entry_mono) / SECOND
            if row['result'] == 'synthetic-lease-claimed':
                # Clamp the I/O budget to the original SQLite grant as well as
                # the service watchdog. The command cannot be issued twice.
                task = store.get(ticket.task_id, ticket.generation)
                remaining = task.contract.expires_at - time_ns() / SECOND
                require(remaining > 4, 'observation-grant-expired')
                deadline = min(deadline, monotonic() + remaining - 4)
        if row['result'] == 'synthetic-lease-claimed':
            shadow, binary, auth, model, session = json.loads((root / 'reader.json').read_text())
            options = SimpleNamespace(require_existing_scope=True, reads=1, model_scope=model, session_scope=session)
            with closing(ShadowObserver(Path(shadow))) as observer:
                asyncio.run(observe(options, observer, binary, Path(auth), deadline, row))
            row['result'] = 'shadow-observed'
    except ERRORS as exc:
        row['result'] = 'failed'
        row['failure'] = str(exc) if type(exc) is RuntimeError else type(exc).__name__
    # Only measurements leave the disposable work directory.
    for attempt in row['attempts']:
        attempt.pop('observation', None)
    timings = resource.getrusage(resource.RUSAGE_SELF)
    row.update(entry_wall_ns=entry_wall, entry_monotonic_ns=entry_mono, pid=os.getpid(),
               user_cpu_seconds=timings.ru_utime, system_cpu_seconds=timings.ru_stime,
               max_rss_kib=timings.ru_maxrss, callback_seconds=(monotonic_ns() - entry_mono) / SECOND)
    with (root / 'callbacks.jsonl').open('a') as audit:
        audit.write(json.dumps(row) + '\n')
    return 0  # The supervisor evaluates the recorded outcome, including bounded failure.


def trial(root, args, report):
    binary, auth = native_binary(), native_auth()
    require(execute([binary, '--version'], timeout=5).stdout.strip() == CODEX_VERSION, 'unreviewed-codex-version')
    require(os.getuid() != 0, 'unprivileged-user-required')
    systemctl('is-system-running')
    shadow = args.shadow.absolute()
    private_dir = shadow.parent.stat()
    require(private_dir.st_uid == os.getuid() and not stat.S_IMODE(private_dir.st_mode) & 0o077,
            'shadow-destination-must-be-owner-only')
    with closing(ShadowObserver(args.shadow_source)) as original:
        descriptor = os.open(shadow, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(descriptor)
        with closing(sqlite3.connect(shadow)) as copy:
            original.db.backup(copy)
    with closing(ShadowObserver(shadow)) as observer:
        require(observer.matches_labels(args.model_scope, args.session_scope, ClockStamp.read().now),
                'previous-shadow-scope-unavailable')
        original_scope = observer._load()
    (root / 'reader.json').write_text(json.dumps([str(shadow), binary, str(auth),
                                                  args.model_scope, args.session_scope]))
    prefix = 'scheduled-quota-' + secrets.token_hex(10)
    db, audit = root / 'tasks.db', root / 'callbacks.jsonl'
    identity = prefix + '-live'
    units = []
    due = ClockStamp.read().now + 85
    try:
        execute([sys.executable, '-m', MODULE, 'seed', str(root), prefix, str(due)], timeout=12)
        stamp = ClockStamp.read()
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            future = SystemdWake(store).scheduler.snapshot(stamp.now).future
            require(len(future) == 1 and future[0].task_id == identity, 'durable-wake-not-reopened')
            expected = future[0]
        token = unit_id(expected)
        name = 'continuum-trial-' + token
        require(all(unit_absent(name + suffix) for suffix in ('.timer', '.service')), 'test-unit-name-collision')
        registration = time_ns()
        require(60 <= due - registration / SECOND <= 120, 'registration-window-outside-approval')
        units.append(name)
        execute(['systemd-run', '--user', '--quiet', '--remain-after-exit', '--unit=' + name,
                 '--on-calendar=' + _calendar(due),
                 '--timer-property=AccuracySec=1s', '--timer-property=Persistent=true',
                 '--property=Type=oneshot', '--property=TimeoutStartSec=29s', '--property=TimeoutStopSec=1s',
                 '--property=KillMode=control-group', '--property=WorkingDirectory=' + str(ROOT),
                 sys.executable, '-m', MODULE, 'callback', str(root), token, stamp.boot,
                 str(stamp.wall_ns), str(stamp.boottime_ns)])
        require(60 <= due - time_ns() / SECOND <= 120, 'registered-window-outside-approval')
        require(systemctl('is-active', name + '.timer').stdout.strip() == 'active'
                and not audit.exists(), 'not-parked')
        report['parked_after_seed_process_exited'] = True
        cutoff = monotonic() + 140
        first = wait_rows(audit, 1, cutoff)[0]
        report['quota_rpc_attempts'] = first['quota_rpc_attempts']
        report['scheduled'] = {key: first[key] for key in ('result', 'callback_seconds', 'attempts')
                               if key in first}
        for key in ('failure', 'server', 'event_counts'):
            if key in first:
                report['scheduled'][key] = first[key]
        require(first['result'] == 'shadow-observed' and first['quota_rpc_attempts'] == 1,
                'scheduled-observation-did-not-complete')
        # Retain the transient service definition without a resident process.
        service = name + '.service'
        while systemctl('show', service, '--property=SubState', '--value').stdout.strip() != 'exited':
            require(monotonic() < cutoff, 'scheduled-service-did-not-exit')
            sleep(0.1)
        report['scheduled'].update(duration(first, name, due, registration))
        require(report['scheduled']['due_to_controller_entry_ms'] >= 0, 'callback-started-before-due')
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            lease = LeaseCoordinator(store).current(identity, 1)
            require(lease is not None and lease.ticket == expected and lease.issued_at is None,
                    'wrong-or-dispatching-lease')
        with closing(ShadowObserver(shadow)) as observer:
            snapshot = observer._load()
            view = observer.view(ClockStamp.read().now)
            require(snapshot.scope == original_scope.scope and snapshot.session_ref == original_scope.session_ref
                    and snapshot.received_at is not None and snapshot.received_at > (original_scope.received_at or 0)
                    and snapshot.ticket is None and view['eligible_to_resume'] is None
                    and bool(view['windows']), 'persisted-shadow-not-confirmed')
        report.update(exact_wake_and_non_dispatching_lease=True, shadow_persisted=True, same_account_binding=True,
                      window_minutes=sorted({window['duration_minutes'] for window in view['windows']}),
                      support='unknown', eligible_to_resume=None)
        replay = systemctl('restart', service, check=False)
        require(replay.returncode == 0, 'duplicate-service-restart-failed')
        repeat = wait_rows(audit, 2, cutoff)[1]
        report['duplicate'] = {'result': repeat['result'], 'quota_rpc_attempts': repeat['quota_rpc_attempts'],
                               'new_process': repeat['pid'] != first['pid']}
        require(report['duplicate'] == {'result': 'wake-already-claimed', 'quota_rpc_attempts': 0,
                                        'new_process': True} and 'server' not in repeat,
                'duplicate-callback-not-blocked')
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            require(LeaseCoordinator(store).current(identity, 1) == lease, 'duplicate-changed-lease')
        with closing(ShadowObserver(shadow)) as observer:
            require(observer._load() == snapshot, 'duplicate-changed-shadow')
    finally:
        try:
            clean_units(units)
            report['test_units_and_timer_stamp_removed'] = True
        finally:
            stop_tasks(db, (identity,))
            report['test_wake_lease_and_grant_retired'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    run = commands.add_parser('run')
    run.add_argument('--run-approved', action='store_true', required=True)
    for key in ('shadow-source', 'shadow', 'evidence'):
        run.add_argument('--' + key, type=Path, required=True)
    run.add_argument('--model-scope', required=True)
    run.add_argument('--session-scope', required=True)
    setup = commands.add_parser('seed')
    setup.add_argument('root', type=Path)
    setup.add_argument('prefix')
    setup.add_argument('due', type=int)
    worker = commands.add_parser('callback')
    worker.add_argument('root', type=Path)
    worker.add_argument('token')
    worker.add_argument('boot')
    worker.add_argument('wall', type=int)
    worker.add_argument('boottime', type=int)
    args = parser.parse_args()
    if args.action == 'seed':
        seed(args.root, args.prefix, {'live': args.due})
        return 0
    if args.action == 'callback':
        return callback(args.root, args.token, ClockStamp(args.boot, args.wall, args.boottime))
    # A normal interrupt must reach the same unit and grant cleanup path.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    started = monotonic()
    report = {'result': 'failed', 'codex_version': CODEX_VERSION, 'timer_count_limit': 1,
              'quota_rpc_limit': 1, 'excludeResetCreditDetails': True, 'model_turns': 0, 'automatic_retries': 0}
    with args.evidence.open('x') as evidence, TemporaryDirectory(prefix='continuum-scheduled-quota-') as tmp:
        try:
            trial(Path(tmp), args, report)
            report['result'] = 'passed'
        except ERRORS as exc:
            report['failure'] = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        report['wall_seconds'] = monotonic() - started
        json.dump(report, evidence, indent=2)
        evidence.write('\n')
    return int(report['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
