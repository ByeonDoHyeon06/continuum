"""A separately authorized, one-shot account advisory probe."""

import argparse
import asyncio
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, time

from continuum.codex_telemetry import ProbeError
from continuum.lifecycle import ContractError
from continuum.quota_observer import AccountReadGrant, ShadowObserver
from experiments.live.controller_restart_live import CODEX_VERSION, authority_ref, native_auth, native_binary
from experiments.live.execution_control_trial import TrialError, launch_config
from experiments.live.quota_pilot import initialize, shutdown, start_server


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-approved', action='store_true', required=True)
    parser.parse_args()
    started = monotonic()
    report = {'result': 'blocked', 'mode': 'account-advisory', 'model_turns': 0,
              'automatic_retries': 0, 'quota_rpc_attempts': 0, 'account_match': 'unknown',
              'model_applicability': 'unknown', 'provider_measured_at': 'unknown',
              'exact_remaining_tokens': 'unknown', 'ordinary_usage_allowed': None, 'eligible_to_resume': None}
    try:
        binary, auth = native_binary(), native_auth()
        if subprocess.check_output([binary, '--version'], text=True, timeout=4).strip() != CODEX_VERSION:
            raise ProbeError('unreviewed-codex-version')
        with TemporaryDirectory(prefix='continuum-account-advisory-') as scratch:
            root = Path(scratch)
            with closing(ShadowObserver(root / 'shadow.db')) as observer:
                asyncio.run(observe(binary, auth, root, observer, started + 25, report))
            with closing(ShadowObserver(root / 'shadow.db')) as reopened:
                view = reopened.view(int(time()))
                if not view.get('account_verified') or view['eligible_to_resume'] is not None:
                    raise ProbeError('persisted-advisory-scope-unverified')
                report.update(result='observed', account_match='verified',
                              ordinary_usage_allowed=view['ordinary_usage_allowed'],
                              window_durations_minutes=sorted({row['duration_minutes'] for row in view['windows']}),
                              persisted_and_reopened=True)
    except (ProbeError, TrialError, ContractError, OSError, sqlite3.Error, subprocess.SubprocessError) as error:
        report['reason'] = str(error) if type(error) is ProbeError else type(error).__name__
    report['wall_seconds'] = monotonic() - started
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report['result'] != 'observed')


if __name__ == '__main__':
    raise SystemExit(main())
