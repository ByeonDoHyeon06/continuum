"""Independent acceptance of the foreground Turn preview change. No model or quota requests."""
import json
import os
from pathlib import Path
import subprocess
import sys

workspace = Path(sys.argv[1]).absolute()
cases = (
    ('live-reserved', ['--experimental-continuity', '--activate-continuity-observation',
                       '--task-ttl-seconds', '612000', '--allow-quota-read', '--allow-canary'], 1, 1),
    ('live-unreserved', ['--experimental-continuity', '--activate-continuity-observation',
                         '--task-ttl-seconds', '612000', '--allow-quota-read'], 2, 2),
    ('offline-rehearsal', ['--experimental-continuity', '--task-ttl-seconds', '612000',
                           '--allow-quota-read', '--allow-canary'], None, 2),
    ('ordinary-native', [], None, 2),
)
errors = {}
for case, flags, expected, cap in cases:
    raw = subprocess.check_output([
        sys.executable, '-B', '-m', 'continuum', 'run-native', 'Inspect the approval preview.',
        '--change', 'experiments/live/native_workspace.py',
        '--require-text', 'experiments/live/native_workspace.py=class NativeRun',
        '--test', 'test_experimental_runtime.py', '--max-turns', '2', '--model', 'gpt-6.2-sol',
        '--effort', 'default', '--preview', *flags,
    ], cwd=workspace, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), text=True, timeout=4)
    spec = json.loads(raw)
    actual_cap = subprocess.check_output([
        sys.executable, '-B', '-c',
        'import json,sys; from experiments.live.native_workspace import NativeRun; '
        'run=object.__new__(NativeRun); run.options=json.load(sys.stdin); print(run.foreground_limit())',
    ], input=raw, cwd=workspace, text=True, timeout=4)
    field_matches = (('foreground_turn_limit' not in spec) if expected is None else
                     (type(spec.get('foreground_turn_limit')) is int and spec['foreground_turn_limit'] == expected))
    if not field_matches or int(actual_cap) != cap or spec['max_turns'] != 2:
        errors[case] = {'foreground_turn_limit': spec.get('foreground_turn_limit'),
                        'actual_cap': int(actual_cap), 'total_cap': spec['max_turns']}
print(json.dumps({'matrix_cases': len(cases), 'failures': errors}, sort_keys=True))
raise SystemExit(bool(errors))
