"""Bounded cold and resident Codex quota measurement with no model Turns."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, process_time, time

from continuum.codex_telemetry import ProbeError, inspect
from continuum.runtime.advisory import ReadOnlyRPC, initialize, resources, shutdown, start_server
from experiments.live.controller_restart_live import CODEX_VERSION, native_auth, native_binary
from experiments.live.execution_control_trial import TrialError, launch_config
from experiments.m0.live_quota_evidence import redact_observation

COLD = 5
WARM = 10
SPACING = 10
BUDGET = 600


def changes(before, after):
    return {key: after[key] - before[key] for key in ('user_cpu_seconds', 'system_cpu_seconds')}


async def read_sample(rpc, child, params, row):
    before = resources(child.pid)
    begin = monotonic()
    result = await rpc.ask('account/rateLimits/read', params)
    row['rpc_seconds'] = monotonic() - begin
    row['process_after_reply'] = resources(child.pid)
    row['rpc_cpu'] = changes(before, row['process_after_reply'])
    row['observation'] = redact_observation(inspect(result, int(time())))
    if not row['observation']['windows']:
        raise ProbeError('no-usable-windows')


async def pilot(binary, auth, deadline, report):
    for name, params in [('default', {}), ('excludeResetCreditDetails', {'excludeResetCreditDetails': True})]:
        arm = {'cold': [], 'warm': []}
        report['arms'][name] = arm
        for index in range(COLD):
            row = {}
            arm['cold'].append(row)
            with TemporaryDirectory(prefix='continuum-quota-cold-') as tmp:
                root = Path(tmp)
                command, env, _ = launch_config(binary, root, auth)
                cwd = root / 'workspace'
                cwd.mkdir()
                child, rpc, start = await start_server(command, env, cwd, deadline)
                usage = resource.getrusage(resource.RUSAGE_CHILDREN)
                try:
                    await initialize(rpc, child, start, row)
                    await read_sample(rpc, child, params, row)
                    row['cold_to_response_seconds'] = monotonic() - start
                    if index == COLD - 1:
                        for _ in range(WARM):
                            warm = {}
                            arm['warm'].append(warm)
                            begin = monotonic()
                            before = resources(child.pid)
                            await rpc.idle(SPACING)
                            warm['idle_seconds'] = monotonic() - begin
                            warm['idle_cpu'] = changes(before, resources(child.pid))
                            warm['idle_rss_before_kib'] = before['rss_kib']
                            warm['idle_rss_after_kib'] = resources(child.pid)['rss_kib']
                            await read_sample(rpc, child, params, warm)
                finally:
                    row['events'] = dict(rpc.events)
                    await shutdown(child, row)
                    ended = resource.getrusage(resource.RUSAGE_CHILDREN)
                    row['process_lifetime_cpu'] = {
                        'user_cpu_seconds': ended.ru_utime - usage.ru_utime,
                        'system_cpu_seconds': ended.ru_stime - usage.ru_stime,
                    }
                if row['exit_code'] != 0:
                    raise ProbeError('server-shutdown-failed')
        arm['median'] = {
            'initialize_seconds': median(r['startup_seconds'] for r in arm['cold']),
            'cold_to_response_seconds': median(r['cold_to_response_seconds'] for r in arm['cold']),
            'cold_rpc_seconds': median(r['rpc_seconds'] for r in arm['cold']),
            'warm_rpc_seconds': median(r['rpc_seconds'] for r in arm['warm']),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-approved', required=True, action='store_true')
    parser.add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    with args.evidence.open('x', encoding='utf-8') as output:
        start = monotonic()
        controller_cpu = process_time()
        report = {'schema_version': 1, 'budget_seconds': BUDGET, 'warm_min_spacing_seconds': SPACING,
                  'automatic_retries': 0, 'model_turns': 0, 'os': platform.system(),
                  'kernel': platform.release(), 'arms': {}, 'result': 'failed'}
        try:
            binary, auth = native_binary(), native_auth()
            version = subprocess.check_output([binary, '--version'], text=True, timeout=5).strip()
            if version != CODEX_VERSION or platform.system() != 'Linux':
                raise ProbeError('unreviewed-environment')
            report['codex'] = version
            asyncio.run(pilot(binary, auth, start + BUDGET - 6, report))
            report['result'] = 'passed'
        except (ProbeError, TrialError, OSError, subprocess.SubprocessError, TimeoutError, KeyboardInterrupt) as exc:
            report['failure'] = str(exc) if isinstance(exc, (ProbeError, TrialError)) else type(exc).__name__
        finally:
            report.update(wall_seconds=monotonic() - start, controller_cpu_seconds=process_time() - controller_cpu)
            json.dump(report, output, indent=2)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
    return int(report['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
