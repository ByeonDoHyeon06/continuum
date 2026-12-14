"""Bounded cold and resident Codex quota measurement with no model Turns."""

import argparse
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import platform
import resource
import signal
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, process_time, time

from continuum.codex_telemetry import MAX_BYTES, ProbeError, _constant, _unique, inspect
from experiments.live.controller_restart_live import CODEX_VERSION, native_auth, native_binary
from experiments.live.execution_control_trial import TrialError, launch_config
from experiments.m0.live_quota_evidence import redact_observation

COLD = 5
WARM = 10
SPACING = 10
BUDGET = 600
METHODS = frozenset(('initialize', 'initialized', 'account/read', 'account/rateLimits/read'))
EVENTS = frozenset(('account/rateLimits/updated', 'account/updated'))


class ReadOnlyRPC:
    def __init__(self, reader, writer, deadline, *, notify=None):
        self.reader, self.writer, self.deadline = reader, writer, deadline
        self.events = Counter()
        self.id = 0
        self.notify = notify

    async def send(self, method, params, request_id, deadline):
        if method not in METHODS:
            raise ProbeError('method-not-allowed')
        # No provider opt-in, forced refresh, or credit operations on this wire.
        if (method == 'account/read' and params != {'refreshToken': False}
                or method == 'account/rateLimits/read'
                and params not in ({}, {'excludeResetCreditDetails': True})):
            raise ProbeError('params-not-allowed')
        message = {'method': method}
        if request_id is not None:
            message.update(id=request_id, params=params)
        try:
            self.writer.write(json.dumps(message).encode() + b'\n')
            async with asyncio.timeout(max(0, deadline - monotonic())):
                await self.writer.drain()
        except TimeoutError as exc:
            raise ProbeError('timeout') from exc
        except OSError as exc:
            raise ProbeError('transport-error') from exc

    async def read(self, deadline, expected):
        try:
            async with asyncio.timeout(max(0, deadline - monotonic())):
                line = await self.reader.readline()
        except TimeoutError:
            if expected is None:
                return
            raise ProbeError('timeout') from None
        except (ValueError, OSError) as exc:
            raise ProbeError('transport-or-message-limit') from exc
        if not line or not line.endswith(b'\n'):
            raise ProbeError('server-exited')
        try:
            message = json.loads(line, object_pairs_hook=_unique, parse_constant=_constant)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ProbeError('invalid-json') from exc
        if type(message) is not dict:
            raise ProbeError('invalid-message')
        if 'method' in message:
            method = message['method']
            if type(method) is not str or 'id' in message:
                raise ProbeError('unexpected-server-request')
            if method.startswith(('turn/', 'thread/', 'item/')):
                raise ProbeError('unexpected-execution-event')
            if method in EVENTS:
                self.events[method] += 1
                if self.notify is not None:
                    self.notify(method, message.get('params'))
            return
        if expected is None or type(message.get('id')) is not int or message['id'] != expected:
            raise ProbeError('unexpected-response-id')
        if 'error' in message:
            raise ProbeError('rpc-error')
        if type(message.get('result')) is not dict:
            raise ProbeError('invalid-result')
        return message['result']

    async def ask(self, method, params, *, timeout=12):
        deadline = min(self.deadline, monotonic() + timeout)
        self.id += 1
        await self.send(method, params, self.id, deadline)
        while monotonic() < deadline:
            response = await self.read(deadline, self.id)
            if response is not None:
                return response
        raise ProbeError('timeout')

    async def idle(self, seconds):
        deadline = monotonic() + seconds
        if deadline >= self.deadline:
            raise ProbeError('wall-budget')
        while monotonic() < deadline:
            await self.read(deadline, None)


def resources(pid):
    proc = Path('/proc') / str(pid)
    times = (proc / 'stat').read_text().rsplit(') ', 1)[1].split()
    status = {key: value.strip() for key, _, value in (line.partition(':')
              for line in (proc / 'status').read_text().splitlines())}
    ticks = os.sysconf('SC_CLK_TCK')
    return {'user_cpu_seconds': int(times[11]) / ticks, 'system_cpu_seconds': int(times[12]) / ticks,
            'rss_kib': int(status.get('VmRSS', '0 kB').split()[0]),
            'rss_high_water_kib': int(status.get('VmHWM', '0 kB').split()[0])}


def changes(before, after):
    return {key: after[key] - before[key] for key in ('user_cpu_seconds', 'system_cpu_seconds')}


async def start_server(command, env, cwd, deadline, *, notify=None):
    start = monotonic()
    child = await asyncio.create_subprocess_exec(
        *command, cwd=cwd, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True, limit=MAX_BYTES,
    )
    return child, ReadOnlyRPC(child.stdout, child.stdin, deadline, notify=notify), start


async def initialize(rpc, child, started, row, *, workspace_routing=False):
    params = {'clientInfo': {'name': 'continuum_quota_read', 'version': '0.0.0'}}
    if workspace_routing:
        params['capabilities'] = {'experimentalApi': True}
    await rpc.ask('initialize', params)
    await rpc.send('initialized', {}, None, rpc.deadline)
    row['startup_seconds'] = monotonic() - started
    row['process_at_initialize'] = resources(child.pid)
    auth_start = monotonic()
    account = await rpc.ask('account/read', {'refreshToken': False})
    if (account.get('account') or {}).get('type') != 'chatgpt':
        raise ProbeError('isolated-chatgpt-auth-unavailable')
    row['account_check_seconds'] = monotonic() - auth_start
    return account


async def shutdown(child, row):
    before = monotonic()
    child.stdin.close()
    try:
        await asyncio.wait_for(child.wait(), 2)
    except TimeoutError:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await asyncio.wait_for(child.wait(), 2)
    row.update(exit_code=child.returncode, shutdown_seconds=monotonic() - before)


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
