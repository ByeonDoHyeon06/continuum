"""Verify one synthetic user timer after closing its registering terminal."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import pty
import secrets
import select
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep, time_ns

from continuum.lease import LeaseCoordinator
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import ClockStamp, SECOND, SystemdWake, _calendar, unit_id
from experiments.live.systemd_wake_trial import (
    MODULE, ROOT, clean_units, duration, execute, require, rows, seed, stop_tasks,
    systemctl, unit_absent, wait_rows,
)


def register(name, db, audit, due, token, stamp, marker):
    try:
        signal.signal(signal.SIGHUP, signal.SIG_DFL)
        require(os.isatty(0) and os.tcgetpgrp(0) == os.getpgrp(), 'child-has-no-foreground-terminal')
        started = time_ns()
        require(60 <= due - started / SECOND <= 120, 'registration-outside-window')
        execute(['systemd-run', '--user', '--quiet', '--unit=' + name,
                 '--on-calendar=' + _calendar(due), '--timer-property=Persistent=true',
                 '--timer-property=AccuracySec=1s', '--property=WorkingDirectory=' + str(ROOT),
                 '--property=RuntimeMaxSec=30s', sys.executable, '-m', MODULE, 'callback',
                 str(db), str(audit), token, stamp.boot, str(stamp.wall_ns), str(stamp.boottime_ns)])
        registered = time_ns()
        require(60 <= due - registered / SECOND <= 120, 'registered-outside-window')
        require(systemctl('is-active', name + '.timer').stdout.strip() == 'active', 'timer-not-active')
        marker.write_text(str(registered))
        os.write(1, b'CONTINUUM-TIMER-REGISTERED\n')
        signal.pause()
    except BaseException:
        os._exit(1)
    os._exit(2)


def trial(root, report):
    tag = 'continuum-tty-trial-' + secrets.token_hex(10)
    identity = tag + '-live'
    db, audit, marker = (root / path for path in ('tasks.db', 'callback.jsonl', 'registered'))
    child = terminal = None
    owns_units = seeded = False
    due = ClockStamp.read().now + 90
    try:
        require(os.getuid() != 0, 'unprivileged-user-required')
        systemctl('is-system-running')
        seed(root, tag, {'live': due})
        seeded = True
        stamp = ClockStamp.read()
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            ticket, = SystemdWake(store).scheduler.snapshot(stamp.now).future
            require(ticket.task_id == identity, 'wrong-initial-wake')
        require(all(unit_absent(tag + suffix) for suffix in ('.timer', '.service')), 'test-unit-collision')
        owns_units = True
        child, terminal = pty.fork()
        if child == 0:
            register(tag, db, audit, due, unit_id(ticket), stamp, marker)
        ready, _, _ = select.select([terminal], [], [], 15)
        require(bool(ready) and b'CONTINUUM-TIMER-REGISTERED' in os.read(terminal, 512)
                and marker.is_file(), 'terminal-registration-failed')
        registration = int(marker.read_text())
        require(not rows(audit), 'callback-before-terminal-close')
        os.close(terminal)
        terminal = None
        cutoff = monotonic() + 5
        while monotonic() < cutoff:
            pid, status = os.waitpid(child, os.WNOHANG)
            if pid:
                child = None
                break
            sleep(0.05)
        require(child is None and os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGHUP,
                'registering-terminal-hangup-not-confirmed')
        exited = time_ns()
        report['terminal_closed_before_due_seconds'] = (due * SECOND - exited) / SECOND
        report['registering_process_exited_on_sighup'] = True
        require(exited < due * SECOND and systemctl('is-active', tag + '.timer').stdout.strip() == 'active',
                'timer-not-persisted-after-hangup')
        entry, = wait_rows(audit, 1, monotonic() + 125)
        require(entry['entry_wall_ns'] >= due * SECOND and entry['entry_wall_ns'] > exited
                and entry['result'] == 'synthetic-lease-claimed', 'unexpected-terminal-trial-callback')
        cutoff = monotonic() + 8
        while systemctl('is-active', tag + '.service', check=False).stdout.strip() in ('activating', 'active'):
            require(monotonic() < cutoff, 'callback-did-not-exit')
            sleep(0.1)
        report['scheduled'] = duration(entry, tag, due, registration)
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            task = store.get(identity, 1)
            lease = LeaseCoordinator(store).current(identity, 1)
            require(task.checkpoint_digest == ticket.checkpoint_digest and lease is not None
                    and lease.ticket == ticket and lease.issued_at is None and len(rows(audit)) == 1,
                    'exact-synthetic-wake-or-lease-unverified')
        report['callback_count'] = 1
        report['exact_wake_and_lease'] = True
    finally:
        if terminal is not None:
            os.close(terminal)
        if child is not None:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(child, 0)
        try:
            if owns_units:
                clean_units([tag])
                report['timer_and_service_removed'] = True
        finally:
            if seeded:
                stop_tasks(db, [identity])
                report['wake_and_lease_retired'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', action='store_true', required=True)
    parser.parse_args()
    report = {'mode': 'systemd-terminal-synthetic', 'quota_rpcs': 0, 'model_turns': 0}
    start = monotonic()
    try:
        with TemporaryDirectory(prefix='continuum-terminal-trial-') as scratch:
            trial(Path(scratch), report)
        report['result'] = 'passed'
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        report.update(result='failed', failure=type(error).__name__)
        if type(error) is RuntimeError:
            report['failure_reason'] = str(error)
    report['wall_seconds'] = monotonic() - start
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
