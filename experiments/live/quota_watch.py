"""A separately approved, short shadow watch on an isolated Codex App Server."""

import argparse
import asyncio
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, time

from continuum.codex_telemetry import ProbeError
from continuum.lifecycle import ContractError
from continuum.quota_observer import MIN_SPACING, ShadowObserver
from continuum.usage import ref
from experiments.live.controller_restart_live import CODEX_VERSION, native_auth, native_binary
from experiments.live.execution_control_trial import TrialError, launch_config
from experiments.live.quota_pilot import changes, initialize, resources, shutdown, start_server

PARAMS = {'excludeResetCreditDetails': True}
FALLBACK_SECONDS = 30
MAX_SECONDS = 180
MAX_READS = 12


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-approved', required=True, action='store_true')
    parser.add_argument('--state', required=True, type=Path)
    parser.add_argument('--model-scope', required=True)
    parser.add_argument('--session-scope', required=True)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--reads', type=int, default=3)
    parser.add_argument('--require-existing-scope', action='store_true')
    args = parser.parse_args(argv)
    if not 15 <= args.seconds <= MAX_SECONDS or not 1 <= args.reads <= MAX_READS:
        parser.error('choose 15–180 seconds and 1–12 read attempts within the separate approval')
    try:
        ref(args.model_scope)
        ref(args.session_scope)
    except ContractError:
        parser.error('supply bounded and nonempty model and session scope labels')
    return args


async def observe(args, observer, binary, auth, deadline, report):
    strict = args.require_existing_scope
    if strict and not observer.matches_labels(args.model_scope, args.session_scope, int(time())):
        raise ProbeError('existing-shadow-scope-required')
    bound = strict
    changed = False

    def notify(method, params):
        nonlocal changed
        now = int(time())
        if method == 'account/updated':
            # The pinned version can announce initial routing for the same owner.
            if isinstance(params, dict) and params.get('reason') == 'workspaceRoutingReady':
                return
            observer.invalidate(now)
            changed = bound
        elif bound and not changed:
            observer.rate_event(params, now)

    with TemporaryDirectory(prefix='continuum-quota-watch-') as tmp:
        root = Path(tmp)
        command, env, _ = launch_config(binary, root, auth)
        cwd = root / 'workspace'
        cwd.mkdir()
        server = {}
        report['server'] = server
        child, rpc, started = await start_server(command, env, cwd, deadline, notify=notify)
        try:
            await initialize(rpc, child, started, server)
            if cooldown := observer.read_cooldown(int(time())):
                await rpc.idle(cooldown)
            for index in range(args.reads):
                # Lock in the read attempt before wire I/O. The first reply
                # establishes whether the native account scope is unchanged.
                ticket = None
                attempt = {'relative_seconds': monotonic() - started}
                report['attempts'].append(attempt)
                try:
                    if strict and not index and not changed:
                        observer.request(int(time()))
                    ticket = observer.claim(int(time()), discover=index == 0 and not strict)
                    if ticket is None or changed:
                        raise ProbeError('shadow-read-not-claimed')
                    before = resources(child.pid)
                    begin = monotonic()
                    if begin >= deadline:
                        raise ProbeError('wall-budget')
                    report['quota_rpc_attempts'] = report.get('quota_rpc_attempts', 0) + 1
                    raw = await rpc.ask('account/rateLimits/read', PARAMS)
                    attempt['rpc_seconds'] = monotonic() - begin
                    attempt['process_after_reply'] = resources(child.pid)
                    attempt['rpc_cpu'] = changes(before, attempt['process_after_reply'])
                    now = int(time())
                    scope = (args.model_scope, args.session_scope) if not index and not strict else None
                    if changed or not observer.ingest(ticket, raw, now, discovery_scope=scope):
                        raise ProbeError('shadow-scope-not-confirmed')
                    bound = True
                    attempt['observation'] = observer.view(now)
                except (ProbeError, ContractError):
                    if ticket is not None:
                        observer.fail(ticket, int(time()))
                    raise

                if index + 1 == args.reads:
                    break
                # Wait on the read-only connection. Events can shorten the
                # fallback, and wall-clock hints never grant execution.
                reply_at = monotonic()
                earliest = reply_at + MIN_SPACING
                fallback = reply_at + FALLBACK_SECONDS
                while monotonic() < deadline - 1:
                    if changed:
                        raise ProbeError('account-scope-changed')
                    due = observer.view(int(time()))['read_due_in_seconds']
                    cooldown = observer.read_cooldown(int(time()))
                    tick = monotonic()
                    if tick >= earliest and not cooldown and (due == 0 or tick >= fallback):
                        observer.request(int(time()))
                        break
                    await rpc.idle(min(1, deadline - monotonic() - 0.1))
                else:
                    break
                if deadline - monotonic() < MIN_SPACING:
                    break
        finally:
            report['event_counts'] = dict(rpc.events)
            await shutdown(child, server)
    if server['exit_code'] != 0:
        raise ProbeError('shadow-server-shutdown-failed')


def main(argv=None):
    args = parse_args(argv)
    started = monotonic()
    report = {'mode': 'shadow', 'result': 'failed', 'attempts': [], 'model_turns': 0, 'automatic_retries': 0}
    try:
        binary, auth = native_binary(), native_auth()
        version = subprocess.check_output([binary, '--version'], text=True, timeout=5).strip()
        if version != CODEX_VERSION or platform.system() != 'Linux':
            raise ProbeError('unreviewed-environment')
        with closing(ShadowObserver(args.state)) as observer:
            fd = os.open(args.state, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                asyncio.run(observe(args, observer, binary, auth, started + args.seconds - 4, report))
            finally:
                os.close(fd)
        report['result'] = 'observed'
    except (ProbeError, TrialError, ContractError, OSError, sqlite3.Error,
            subprocess.SubprocessError, TimeoutError, KeyboardInterrupt) as exc:
        report['failure'] = str(exc) if isinstance(exc, (ProbeError, TrialError, ContractError)) else type(exc).__name__
    report['wall_seconds'] = monotonic() - started
    print(json.dumps(report, indent=2))
    return int(report['result'] != 'observed')


if __name__ == '__main__':
    raise SystemExit(main())
