"""Run a bounded zero-inference trial against the current systemd user manager."""

from contextlib import closing, redirect_stdout
import argparse
import io
import json
import os
from pathlib import Path
import resource
import secrets
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, monotonic_ns, sleep, time_ns

from continuum.drain import BoundaryEvent, DrainEpisode, Signal
from continuum.lease import LeaseCoordinator
from continuum.lifecycle import Action, ExecutionBinding, RequestContract
from continuum.portability import CriterionEvidence
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import ClockStamp, SECOND, SystemdWake, _calendar, main as callback_main, unit_id

MODULE = 'experiments.live.systemd_wake_trial'
ROOT = Path(__file__).resolve().parents[2]
ROLES = ('live', 'canceled')


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def execute(args, *, cwd=ROOT, timeout=8, check=True):
    return subprocess.run(args, cwd=cwd, timeout=timeout, check=check,
                          text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def systemctl(*args, check=True):
    return execute(['systemctl', '--user', *args], check=check)


def seed(root, prefix, due, *, scope_digest=None):
    workspace = root / 'fixture'
    workspace.mkdir()
    execute(['git', 'init', '-q', '-b', 'main'], cwd=workspace)
    execute(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
             'commit', '--allow-empty', '-qm', 'fixture'], cwd=workspace)
    now = ClockStamp.read().now
    db = root / 'tasks.db'
    with closing(OfflineTaskStore(db)) as store:
        ctl = SimulationController(store)
        provider = FakeProvider('fake:systemd-trial')
        for role in due:
            identity = prefix + '-' + role
            expires = due[role] + 120
            contract = RequestContract(identity, 1, 'synthetic-request', 'synthetic-scope',
                                       ('fixture',), expires, 2, True, 'a'*64, scope_digest or 'b'*64,
                                       'fixture-workspace', 'synthetic-grant-' + role, ('read',), ('code',))
            binding = ExecutionBinding(provider.name, 'synthetic-account', identity, 'fixture-workspace',
                                       'synthetic-config', 'synthetic-authority', 'binding-' + role, 1,
                                       'synthetic-grant-' + role, ('read',), ('code',))
            task = ctl.start(provider, ctl.activate(provider, contract, binding, now, explicit_opt_in=True), now)
            task = ctl.drain(provider, task, now).task
            episode = DrainEpisode(task, at=now, deadline=now + 10, operations=(),
                                   inventory_complete=True, inventory_receipt='empty-inventory')
            episode.accept(BoundaryEvent(episode.fence, 1, now, Signal.QUIESCENT, 'idle'), now=now)
            episode.capture(ctl, provider, task, now, root=workspace, allowed_paths=(), due_at=due[role],
                            native_history_ref='synthetic-empty-history', progress_ref='fixture',
                            next_action_ref='observe-only', criteria=(CriterionEvidence('fixture', 'unknown'),),
                            data_classes=('code',), explicitly_authorized=True)


def measured_callback(db, path, token, boot, wall, boot_ns):
    entry_wall, entry_mono = time_ns(), monotonic_ns()
    out = io.StringIO()
    with redirect_stdout(out):
        code = callback_main(['--db', db, 'callback', token, boot, wall, boot_ns])
    timings = resource.getrusage(resource.RUSAGE_SELF)
    row = {'entry_wall_ns': entry_wall, 'entry_monotonic_ns': entry_mono,
           'controller_seconds': (monotonic_ns() - entry_mono) / SECOND,
           'user_cpu_seconds': timings.ru_utime, 'system_cpu_seconds': timings.ru_stime,
           'max_rss_kib': timings.ru_maxrss, 'pid': os.getpid(), **json.loads(out.getvalue())}
    with Path(path).open('a') as audit:
        audit.write(json.dumps(row) + '\n')
    return code


def stop_tasks(db, identities):
    if not db.is_file():
        return
    with closing(OfflineTaskStore(db, existing_only=True)) as store:
        ctl = SimulationController(store)
        provider = FakeProvider('fake:systemd-trial')
        for identity in identities:
            task = store.get(identity, 1)
            if task.state.value != 'canceled':
                ctl.stop(task, ClockStamp.read().now, action=Action.CANCEL)
        require(store.db.execute('SELECT COUNT(*) FROM wakes WHERE retired_revision IS NULL').fetchone()[0] == 0,
                'active-wakes-remain')
        require(store.db.execute('SELECT COUNT(*) FROM leases').fetchone()[0] == 0, 'active-leases-remain')


def clean_units(names):
    state_dir = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'systemd/timers'
    for name in names:
        timer, service = name + '.timer', name + '.service'
        systemctl('stop', timer, service, check=False)
        systemctl('clean', '--what=state', timer, check=False)
        stamp = state_dir / ('stamp-' + timer)
        try:
            info = stamp.lstat()
        except FileNotFoundError:
            continue
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid(), 'unexpected-test-timer-stamp')
        stamp.unlink()
    until = monotonic() + 5
    while not all(unit_absent(name + suffix) for name in names for suffix in ('.timer', '.service')):
        require(monotonic() < until, 'test-unit-still-loaded')
        sleep(0.2)
    for name in names:
        require(not (state_dir / ('stamp-' + name + '.timer')).exists(), 'timer-stamp-remains')


def unit_absent(unit):
    shown = systemctl('show', unit, '--property=LoadState,ActiveState', check=False).stdout
    return 'LoadState=not-found' in shown and 'ActiveState=inactive' in shown


def rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def wait_rows(path, count, deadline):
    while monotonic() < deadline:
        existing = rows(path)
        if len(existing) >= count:
            return existing
        sleep(0.4)
    raise RuntimeError('timed-out-waiting-for-systemd-callback')


def duration(row, name, due, registration):
    details = systemctl('show', name + '.service',
                        '--property=ExecMainStartTimestampMonotonic,MainPID,Result,MemoryPeak,CPUUsageNSec').stdout
    info = dict(line.split('=', 1) for line in details.splitlines() if '=' in line)
    require(info.get('Result') == 'success' and info.get('MainPID') == '0', 'callback-service-not-finished')
    launch_ns = int(info.get('ExecMainStartTimestampMonotonic') or 0) * 1000
    launch_to_entry = (row['entry_monotonic_ns'] - launch_ns) / 10**6 if (
        0 < launch_ns <= row['entry_monotonic_ns']) else None
    return {'result': row['result'],
            'registration_to_due_seconds': due - registration / SECOND,
            'due_to_controller_entry_ms': (row['entry_wall_ns'] - due * SECOND) / 10**6,
            'systemd_exec_to_controller_entry_ms': launch_to_entry,
            'controller_initialize_and_claim_ms': row['controller_seconds'] * 1000,
            'user_cpu_seconds': row['user_cpu_seconds'], 'system_cpu_seconds': row['system_cpu_seconds'],
            'max_rss_kib': row['max_rss_kib']}


def trial(root, report):
    prefix = 'systemd-trial-' + secrets.token_hex(10)
    owned = []
    db = root / 'tasks.db'
    audit = {role: root / (role + '.jsonl') for role in ROLES}
    start = time_ns() // SECOND
    due = {'live': start + 85, 'canceled': start + 100}
    identities = {role: prefix + '-' + role for role in ROLES}
    registered = {}
    seeded = False
    try:
        execute([sys.executable, '-m', MODULE, 'seed', str(root), prefix,
                 str(due['live']), str(due['canceled'])], timeout=12)
        seeded = True
        stamp = ClockStamp.read()
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            adapter = SystemdWake(store)
            tickets = {t.task_id: t for t in adapter.scheduler.snapshot(stamp.now).future}
            require(set(tickets) == set(identities.values()), 'durable-wakes-not-reopened')
            expected = {role: tickets[identities[role]] for role in ROLES}
            names = {role: 'continuum-trial-' + unit_id(t) for role, t in expected.items()}
            checkpoints = {role: t.checkpoint_digest for role, t in expected.items()}
        report['existing_state_reopened_before_registration'] = True
        report['seed_process_exited_before_registration'] = True
        uid = os.getuid()
        require(uid != 0, 'unprivileged-user-required')
        systemctl('is-system-running')
        for role in ROLES:
            name = names[role]
            require(all(unit_absent(name + suffix) for suffix in ('.timer', '.service')),
                    'test-unit-name-collision')
            registered[role] = time_ns()
            delta = due[role] - registered[role] / SECOND
            require(60 <= delta <= 120, 'registration-window-outside-approval')
            cmd = [sys.executable, '-m', MODULE, 'callback', str(db), str(audit[role]),
                   unit_id(expected[role]), stamp.boot, str(stamp.wall_ns), str(stamp.boottime_ns)]
            owned.append(name)
            execute(['systemd-run', '--user', '--quiet', '--unit=' + name,
                     '--on-calendar=' + _calendar(due[role]), '--timer-property=Persistent=true',
                     '--timer-property=AccuracySec=1s', '--timer-property=OnClockChange=true',
                     '--property=WorkingDirectory=' + str(ROOT), *cmd])
            require(systemctl('is-active', names[role] + '.timer').stdout.strip() == 'active', 'timer-not-active')
            require(60 <= due[role] - time_ns() / SECOND <= 120, 'registered-window-outside-approval')
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            SimulationController(store).stop(store.get(identities['canceled'], 1),
                                              ClockStamp.read().now, action=Action.CANCEL)
        require(all(not p.exists() for p in audit.values()), 'callback-before-controller-exit')
        report['quiet_interval_without_controller_or_app_server'] = True
        cutoff = monotonic() + 170
        live = wait_rows(audit['live'], 1, cutoff)[0]
        canceled = wait_rows(audit['canceled'], 1, cutoff)[0]
        require(live['result'] == 'synthetic-lease-claimed' and canceled['result'] == 'wake-unavailable',
                'unexpected-scheduled-callback-result')
        report['scheduled'] = {role: duration(row, names[role], due[role], registered[role])
                               for role, row in (('live', live), ('canceled', canceled))}
        require(all(row['due_to_controller_entry_ms'] >= 0 for row in report['scheduled'].values()),
                'scheduled-callback-started-early')
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            leases = LeaseCoordinator(store)
            first = leases.current(identities['live'], 1)
            task = store.get(identities['live'], 1)
            require(first is not None and first.ticket == expected['live'] and first.issued_at is None
                    and task.checkpoint_digest == checkpoints['live']
                    and task.revision == expected['live'].revision,
                    'durable-lease-or-checkpoint-mismatch')
            require(leases.current(identities['canceled'], 1) is None
                    and store.pending_wake(identities['canceled'], 1) is None, 'canceled-lease-or-wake-exists')
        systemctl('start', names['live'] + '.service')
        repeat = wait_rows(audit['live'], 2, cutoff)[1]
        require(repeat['result'] == 'wake-already-claimed' and repeat['pid'] != live['pid'],
                'duplicate-not-blocked-in-new-process')
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            require(LeaseCoordinator(store).current(identities['live'], 1) == first,
                    'duplicate-changed-original-lease')
        report.update(exact_wake_and_checkpoint_reopened=True, sole_non_dispatching_lease=True,
                      canceled_callback_blocked=True, duplicate_callback_blocked=True)
    finally:
        try:
            clean_units(owned)
            report['no_test_units_or_timer_stamps'] = True
        finally:
            if seeded:
                stop_tasks(db, tuple(identities.values()))
                report['no_live_reservations_or_leases'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    run = commands.add_parser('run')
    run.add_argument('--run-approved', action='store_true', required=True)
    run.add_argument('--evidence', type=Path, required=True)
    setup = commands.add_parser('seed')
    setup.add_argument('root', type=Path)
    setup.add_argument('prefix')
    setup.add_argument('due', type=int, nargs=2)
    callback = commands.add_parser('callback')
    callback.add_argument('argv', nargs=6)
    args = parser.parse_args()
    if args.action == 'seed':
        seed(args.root, args.prefix, dict(zip(ROLES, args.due)))
        return 0
    if args.action == 'callback':
        return measured_callback(*args.argv)
    started = monotonic()
    report = {'result': 'failed', 'max_duration_seconds': 600, 'timer_count': 2,
              'model_turns': 0, 'quota_reads': 0}
    with args.evidence.open('x') as file, TemporaryDirectory(prefix='continuum-systemd-live-') as tmp:
        try:
            trial(Path(tmp), report)
            report['result'] = 'passed'
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            report['failure'] = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        report['duration_seconds'] = monotonic() - started
        json.dump(report, file, indent=2)
        file.write('\n')
    return int(report['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
