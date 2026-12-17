"""Allowlisted account advisory transport for the installed Codex runtime."""

import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import secrets
import signal
from time import monotonic, time

from continuum.codex_telemetry import MAX_BYTES, ProbeError, _constant, _unique
from continuum.lifecycle import ContractError
from continuum.quota_observer import AccountReadGrant

from .protocol import TrialError, authority_ref, launch_config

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


async def observe(binary, auth, root, observer, deadline, report, *,
                  account_only=False, expected_account=None, expected_credential=None,
                  observation_generation=None, expires_at=None):
    changed = False
    auth_ref = authority_ref(auth)
    if expected_credential is not None and auth_ref != expected_credential:
        raise ProbeError('scheduled-advisory-credential-changed')

    def notify(method, params):
        nonlocal changed
        if method == 'account/updated' and (type(params) is not dict or params.get('reason') != 'workspaceRoutingReady'):
            changed = True
            observer.invalidate(int(time()))

    command, env, _ = launch_config(binary, root, auth)
    cwd = root / 'workspace'
    cwd.mkdir()
    server = report['server'] = {}
    child, rpc, started = await start_server(command, env, cwd, deadline, notify=notify)
    try:
        account = await initialize(rpc, child, started, server, workspace_routing=True)
        generation = observation_generation or secrets.token_hex(16)
        receipt = {'account_receipt': account, 'auth_generation': generation}
        scope = observer.advisory_scope(**receipt)
        report['independent_account_evidence'] = scope is not None and not changed
        if scope is None or changed or authority_ref(auth) != auth_ref:
            raise ProbeError('independent-account-evidence-unavailable')
        now = int(time())
        quota_scope, authority = scope
        if expected_account is not None and quota_scope.account_ref != expected_account:
            raise ProbeError('scheduled-advisory-account-changed')
        if not account_only:
            expires = now + 20 if expires_at is None else min(now + 20, expires_at)
            grant = AccountReadGrant(quota_scope.account_ref, authority, now, expires, True)
            ticket = observer.claim_advisory(grant, now, **receipt)
            if ticket is None or monotonic() >= deadline:
                raise ProbeError('advisory-read-not-authorized')
            begin = monotonic()
            report['quota_rpc_attempts'] = 1
            try:
                reply = await rpc.ask('account/rateLimits/read', {'excludeResetCreditDetails': True})
                report['quota_rpc_seconds'] = monotonic() - begin
                if changed or authority_ref(auth) != auth_ref or not observer.ingest_advisory(
                        ticket, grant, reply, int(time()), **receipt):
                    raise ProbeError('advisory-reply-account-or-authority-unverified')
            except (ProbeError, ContractError, OSError, TrialError):
                observer.fail(ticket, int(time()))
                raise
    finally:
        await shutdown(child, server)
    if server['exit_code'] != 0:
        raise ProbeError('advisory-server-shutdown-failed')
    return quota_scope.account_ref
