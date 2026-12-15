"""One approved synthetic systemd Wake with an account-scoped Advisory read."""

import argparse
import asyncio
from contextlib import closing
import json
import os
from pathlib import Path
import resource
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, monotonic_ns, sleep, time_ns

from continuum.codec import canonical
from continuum.lease import LeaseCoordinator
from continuum.quota_observer import ShadowObserver
from continuum.store import OfflineTaskStore, _hash
from continuum.systemd_wake import ClockStamp, SECOND, SystemdWake, _calendar, unit_id
from experiments.live.account_advisory_trial import observe
from experiments.live.controller_restart_live import CODEX_VERSION, authority_ref, native_auth, native_binary
from experiments.live.scheduled_quota_trial import ERRORS
from experiments.live.systemd_wake_trial import (
    ROOT, clean_units, duration, execute, require, seed, stop_tasks, systemctl, unit_absent, wait_rows,
)

MODULE = 'experiments.live.scheduled_advisory_trial'


def callback(root, token, projected):
    entry_wall, entry_mono = time_ns(), monotonic_ns()
    row = {'result': 'failed', 'quota_rpc_attempts': 0, 'controller_seconds': 0}
    try:
        plan = json.loads((root / 'read.json').read_text())
        with closing(OfflineTaskStore(root / 'tasks.db', existing_only=True)) as store:
            current = ClockStamp.read()
            host = SystemdWake(store)
            ticket, reason = host.due_ticket(token, projected, current)
            require(ticket is not None, reason)
            task = store.get(ticket.task_id, ticket.generation)
            require(task.binding.provider == 'fake:systemd-trial' and task.checkpoint_digest == ticket.checkpoint_digest
                    and task.contract.scope_digest == _hash(canonical(plan)) and ticket.due_at == plan['due'],
                    'synthetic-advisory-plan-unverified')
            lease, reason = host.claim_lease(token, projected, current)
            row.update(result=reason, controller_seconds=(monotonic_ns() - entry_mono) / SECOND)
            if lease is not None:
                require(lease.ticket == ticket and lease.issued_at is None, 'wrong-advisory-read-lease')
                remaining = ticket.expires_at - time_ns() / SECOND
                require(remaining > 4, 'advisory-read-expired')
        if lease is not None:
            binary, auth = Path(plan['binary']), Path(plan['auth'])
            require(os.environ.get('PATH') == os.defpath and binary.is_absolute() and os.access(binary, os.X_OK)
                    and auth.is_absolute() and auth.is_file() and not auth.is_symlink()
                    and authority_ref(binary) == plan['binary_identity']
                    and authority_ref(auth) == plan['credential'], 'scheduled-advisory-runtime-changed')
            row['pinned_execution_environment'] = True
            reader = root / 'scheduled-reader'
            reader.mkdir(mode=0o700)
            deadline = min(entry_mono / SECOND + 25, monotonic() + remaining - 4)
            with closing(ShadowObserver(root / 'shadow.db')) as observer:
                asyncio.run(observe(str(binary), auth, reader, observer, deadline, row,
                                    expected_account=plan['account'], expected_credential=plan['credential']))
            row['result'] = 'account-advisory-observed'
    except ERRORS as error:
        row['result'] = 'failed'
        row['failure'] = str(error) if isinstance(error, (RuntimeError, ValueError)) else type(error).__name__
    resources = resource.getrusage(resource.RUSAGE_SELF)
    row.update(entry_wall_ns=entry_wall, entry_monotonic_ns=entry_mono, pid=os.getpid(),
               user_cpu_seconds=resources.ru_utime, system_cpu_seconds=resources.ru_stime,
               max_rss_kib=resources.ru_maxrss)
    with (root / 'callbacks.jsonl').open('a') as file:
        file.write(json.dumps(row) + '\n')


def trial(root, report):
    binary, auth = Path(native_binary()).resolve(), native_auth()
    service_environment = {'PATH': os.defpath, 'LANG': 'C'}
    require(os.getuid() != 0 and binary.is_absolute() and os.access(binary, os.X_OK)
            and auth.is_absolute() and auth.is_file() and not auth.is_symlink()
            and all(shutil.which(name, path=os.defpath) for name in ('unshare', 'sh', 'mount'))
            and subprocess.check_output([binary, '--version'], env=service_environment, cwd=ROOT,
                                        timeout=4, text=True).strip() == CODEX_VERSION,
            'unreviewed-advisory-environment')
    report['pre_registration_runtime_verified'] = True
    systemctl('is-system-running')
    credential = authority_ref(auth)
    preflight = root / 'identity-reader'
    preflight.mkdir(mode=0o700)
    identity_result = report['identity_preflight'] = {'quota_rpc_attempts': 0}
    with closing(ShadowObserver(root / 'shadow.db')) as observer:
        account = asyncio.run(observe(str(binary), auth, preflight, observer, monotonic() + 25, identity_result,
                                      account_only=True, expected_credential=credential))
    tag = 'continuum-advisory-trial-' + secrets.token_hex(10)
    task_id, db, audit = tag + '-live', root / 'tasks.db', root / 'callbacks.jsonl'
    due = ClockStamp.read().now + 90
    plan = {'account': account, 'credential': credential, 'due': due,
            'binary': str(binary), 'binary_identity': authority_ref(binary), 'auth': str(auth)}
    (root / 'read.json').write_text(canonical(plan))
    units = []
    try:
        seed(root, tag, {'live': due}, scope_digest=_hash(canonical(plan)))
        stamp = ClockStamp.read()
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            expected, = SystemdWake(store).scheduler.snapshot(stamp.now).future
            require(expected.task_id == task_id, 'synthetic-advisory-wake-missing')
        token = unit_id(expected)
        require(all(unit_absent(tag + suffix) for suffix in ('.timer', '.service')), 'test-unit-name-collision')
        command = [sys.executable, '-m', MODULE, 'callback', str(root), token,
                   stamp.boot, str(stamp.wall_ns), str(stamp.boottime_ns)]
        units.append(tag)
        registration = time_ns()
        require(60 <= due - registration / SECOND <= 120, 'registration-window-outside-approval')
        execute(['systemd-run', '--user', '--quiet', '--remain-after-exit', '--unit=' + tag,
                 '--on-calendar=' + _calendar(due), '--timer-property=AccuracySec=1s',
                 '--setenv=PATH=' + os.defpath,
                 '--property=Type=oneshot', '--property=TimeoutStartSec=29s', '--property=TimeoutStopSec=1s',
                 '--property=KillMode=control-group', '--property=WorkingDirectory=' + str(ROOT), *command])
        require(60 <= due - time_ns() / SECOND <= 120, 'registered-window-outside-approval')
        require(systemctl('is-active', tag + '.timer').stdout.strip() == 'active' and not audit.exists(),
                'advisory-controller-not-parked')
        cutoff = monotonic() + 140
        first = wait_rows(audit, 1, cutoff)[0]
        report['quota_rpc_attempts'] = first['quota_rpc_attempts']
        report['callback'] = {key: first[key] for key in first if key in (
            'result', 'failure', 'independent_account_evidence', 'pinned_execution_environment',
            'quota_rpc_attempts', 'quota_rpc_seconds', 'server')}
        require(first['result'] == 'account-advisory-observed' and first['quota_rpc_attempts'] == 1,
                'scheduled-advisory-not-observed')
        service = tag + '.service'
        while systemctl('show', service, '--property=SubState', '--value').stdout.strip() != 'exited':
            require(monotonic() < cutoff, 'advisory-service-did-not-exit')
            sleep(0.1)
        report['callback'].update(duration(first, tag, due, registration))
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            lease = LeaseCoordinator(store).current(task_id, 1)
            require(lease is not None and lease.ticket == expected and lease.issued_at is None,
                    'missing-exact-nondispatching-advisory-lease')
        with closing(ShadowObserver(root / 'shadow.db')) as observer:
            saved = observer._load()
            view = observer.view(ClockStamp.read().now)
            require(saved.scope.account_ref == account and saved.ticket is None and view['account_verified']
                    and view['eligible_to_resume'] is None and view['windows'], 'persisted-advisory-unverified')
        report.update(same_account=True, shadow_persisted=True, model_applicability='unknown',
                      provider_measured_at='unknown', eligible_to_resume=None,
                      ordinary_usage_allowed=view['ordinary_usage_allowed'],
                      window_minutes=sorted({window['duration_minutes'] for window in view['windows']}))
        # Invoke the identical callback again without registering a second timer.
        subprocess.run(command, cwd=ROOT, env=os.environ | service_environment, check=True, timeout=8,
                       capture_output=True)
        repeated = wait_rows(audit, 2, cutoff)[1]
        report['duplicate'] = {'result': repeated['result'], 'quota_rpc_attempts': repeated['quota_rpc_attempts'],
                               'fresh_process': repeated['pid'] != first['pid']}
        require(report['duplicate'] == {'result': 'wake-already-claimed', 'quota_rpc_attempts': 0, 'fresh_process': True}
                and 'server' not in repeated, 'advisory-duplicate-not-blocked-before-app-server')
        with closing(ShadowObserver(root / 'shadow.db')) as observer:
            require(observer._load() == saved, 'advisory-duplicate-changed-shadow')
    finally:
        try:
            clean_units(units)
            report['test_units_removed'] = True
        finally:
            stop_tasks(db, (task_id,))
            report['test_wake_and_lease_retired'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('run').add_argument('--run-approved', action='store_true', required=True)
    worker = commands.add_parser('callback')
    worker.add_argument('root', type=Path)
    worker.add_argument('token')
    worker.add_argument('boot')
    worker.add_argument('wall', type=int)
    worker.add_argument('boottime', type=int)
    args = parser.parse_args()
    if args.command == 'callback':
        callback(args.root, args.token, ClockStamp(args.boot, args.wall, args.boottime))
        return 0
    start = monotonic()
    report = {'mode': 'synthetic-wake-live-account-advisory', 'result': 'failed',
              'quota_rpc_attempts': 0, 'model_turns': 0, 'automatic_retries': 0}
    try:
        with TemporaryDirectory(prefix='continuum-scheduled-advisory-') as temporary:
            trial(Path(temporary), report)
        report['result'] = 'passed'
    except ERRORS as error:
        report['failure'] = str(error) if isinstance(error, (RuntimeError, ValueError)) else type(error).__name__
    report['wall_seconds'] = monotonic() - start
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
