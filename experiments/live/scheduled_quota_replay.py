"""Exercise revised systemd replay on a consumed synthetic Wake without authentication."""

from contextlib import closing
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from continuum.lease import LeaseCoordinator
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import ClockStamp, SystemdWake, _calendar, unit_id
from experiments.live.scheduled_quota_trial import MODULE
from experiments.live.systemd_wake_trial import ROOT, clean_units, execute, require, seed, stop_tasks, systemctl, wait_rows


def replay(root, result):
    db, audit = root / 'tasks.db', root / 'callbacks.jsonl'
    prefix = 'scheduled-replay-' + secrets.token_hex(8)
    identity = prefix + '-live'
    stamp = ClockStamp.read()
    due = stamp.now + 3
    seed(root, prefix, {'live': due})
    names = []
    try:
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            ticket, = SystemdWake(store).scheduler.snapshot(stamp.now).future
            token = unit_id(ticket)
            while ClockStamp.read().now < due + 1:
                sleep(0.1)
            require(SystemdWake(store).claim(token, stamp, ClockStamp.read()) == 'synthetic-lease-claimed',
                    'seeded-wake-not-consumed')
            lease = LeaseCoordinator(store).current(identity, 1)
        # No reader configuration or credentials are supplied. Both callbacks
        # must return the exact Lease refusal, rather than reach the reader.
        name = 'continuum-trial-' + token
        names.append(name)
        scheduled = ClockStamp.read().now + 3
        execute(['systemd-run', '--user', '--quiet', '--remain-after-exit', '--unit=' + name,
                 '--on-calendar=' + _calendar(scheduled), '--timer-property=AccuracySec=1s',
                 '--timer-property=Persistent=true', '--property=Type=oneshot', '--property=TimeoutStartSec=29s',
                 '--property=TimeoutStopSec=1s', '--property=KillMode=control-group',
                 '--property=WorkingDirectory=' + str(ROOT), sys.executable, '-m', MODULE, 'callback',
                 str(root), token, stamp.boot, str(stamp.wall_ns), str(stamp.boottime_ns)])
        until = monotonic() + 24
        first = wait_rows(audit, 1, until)[0]
        service = name + '.service'
        while systemctl('show', service, '--property=SubState', '--value').stdout.strip() != 'exited':
            require(monotonic() < until, 'initial-service-did-not-exit')
            sleep(0.1)
        systemctl('restart', service)
        repeat = wait_rows(audit, 2, until)[1]
        for row in (first, repeat):
            require(row['result'] == 'wake-already-claimed' and row['quota_rpc_attempts'] == 0
                    and 'server' not in row, 'callback-reached-reader')
        require(first['pid'] != repeat['pid'], 'expected-two-independent-processes')
        with closing(OfflineTaskStore(db, existing_only=True)) as store:
            require(LeaseCoordinator(store).current(identity, 1) == lease, 'replay-changed-original-lease')
        result.update(callback_results=[first['result'], repeat['result']], independent_processes=True,
                      reader_setup_reached=False, lease_unchanged=True)
    finally:
        try:
            clean_units(names)
            result['test_units_and_stamp_removed'] = True
        finally:
            stop_tasks(db, (identity,))
            result['test_wake_lease_and_grant_retired'] = True


def main():
    result = {'result': 'failed', 'authentication': False, 'model_turns': 0, 'quota_rpcs': 0}
    started = monotonic()
    with TemporaryDirectory(prefix='continuum-consumed-wake-') as root:
        try:
            replay(Path(root), result)
            result['result'] = 'passed'
        except (RuntimeError, OSError) as error:
            result['failure'] = str(error) if type(error) is RuntimeError else type(error).__name__
        finally:
            result['wall_seconds'] = monotonic() - started
            print(json.dumps(result, indent=2))
    return int(result['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
