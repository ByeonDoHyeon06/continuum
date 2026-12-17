"""A separately authorized, one-shot account advisory probe."""

import argparse
import asyncio
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, time

from continuum.codex_telemetry import ProbeError
from continuum.lifecycle import ContractError
from continuum.quota_observer import AccountReadGrant, ShadowObserver
from continuum.runtime.advisory import observe
from continuum.runtime.protocol import CODEX_VERSION, TrialError, native_auth, native_binary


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
