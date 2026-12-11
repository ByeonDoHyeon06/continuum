"""Capture shareable evidence from one explicitly authorized Codex quota read."""

import argparse
import hashlib
import json
import platform
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic


ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / 'continuum/codex_telemetry.py'


def redact_observation(report):
    # Project the existing diagnostic's normalized output before writing anything.
    if report.get('status') == 'blocked':
        reason = report.get('reason')
        if reason not in ('codex-not-installed', 'read-failed'):
            reason = 'unknown'
        return {'status': 'blocked', 'reason': reason}

    windows = []
    for window in report['windows']:
        reset_at = window['reset_at']
        reset = 'unknown'
        if reset_at is not None:
            reset = 'future' if reset_at > report['received_at'] else 'elapsed'
        windows.append({
            'bucket': window['bucket'],
            'window': window['window'],
            'duration_minutes': window['duration_minutes'],
            'reset_hint_at_receipt': reset,
        })
    return {
        'status': 'diagnostic-response' if windows else 'no-usable-windows',
        'received_at_utc': datetime.fromtimestamp(report['received_at'], timezone.utc).isoformat(),
        'ordinary_usage_permission_reported': report['ordinary_usage_allowed'] is not None,
        'support': report['support'],
        'coverage_complete': report['coverage_complete'],
        'eligible_to_resume': report['eligible_to_resume'],
        'windows': windows,
        'issues': report['issues'],
    }


def cli_environment(workspace):
    version = subprocess.run(['codex', '--version'], cwd=workspace, capture_output=True, timeout=10)
    match = re.fullmatch(rb'codex-cli [0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.+-]+)?',
                         version.stdout.strip())
    status = subprocess.run(['codex', 'login', 'status'], cwd=workspace, capture_output=True, timeout=10)
    auth = 'unknown'
    for line in (status.stdout + b'\n' + status.stderr).splitlines():
        if line.startswith(b'Logged in using ChatGPT'):
            auth = 'chatgpt'
        elif re.match(rb'Logged in using (?:an )?API key', line):
            auth = 'api-key'
        elif line == b'Not logged in':
            auth = 'signed-out'
    return {
        'codex': match.group().decode('ascii') if version.returncode == 0 and match else 'unknown',
        'cli_auth_mode': auth,
        'cli_login_status_exit_code': status.returncode,
        'os': platform.freedesktop_os_release()['PRETTY_NAME'],
        'kernel': platform.release(),
        'architecture': platform.machine(),
        'python': platform.python_version(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--read-quota', action='store_true', required=True)
    parser.parse_args()
    if sys.platform != 'linux' or not Path('/usr/bin/time').is_file():
        parser.error('Linux and GNU /usr/bin/time are required for comparable resource units')

    with tempfile.TemporaryDirectory(prefix='continuum-phase-a-') as workspace:
        timing = Path(workspace) / 'timing'
        try:
            environment = cli_environment(workspace)
        except (OSError, subprocess.TimeoutExpired):
            print(json.dumps({'status': 'blocked', 'reason': 'codex-preflight-failed'}))
            return 3
        start = monotonic()
        probe = subprocess.run([
            '/usr/bin/time', '-q', '-o', str(timing), '-f', '%U %S %M',
            'env', f'PYTHONPATH={ROOT}', sys.executable, '-m', 'continuum.codex_telemetry', '--read-quota',
        ], cwd=workspace, capture_output=True)
        wall_seconds = monotonic() - start
        user, system, peak_rss = timing.read_text().split()

    try:
        observation = redact_observation(json.loads(probe.stdout))
    except (ValueError, KeyError, TypeError):
        observation = {'status': 'blocked', 'reason': 'diagnostic-output-unavailable'}
    print(json.dumps({
        'schema_version': 1,
        'environment': environment,
        'repository_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'diagnostic_source_sha256': hashlib.sha256(PROBE.read_bytes()).hexdigest(),
        'diagnostic_exit_code': probe.returncode,
        'resources': {'wall_seconds': wall_seconds, 'user_cpu_seconds': float(user),
                      'system_cpu_seconds': float(system), 'max_rss_kib': int(peak_rss)},
        'observation': observation,
    }, indent=2))
    if observation['status'] == 'blocked':
        return probe.returncode or 4
    return probe.returncode


if __name__ == '__main__':
    raise SystemExit(main())
