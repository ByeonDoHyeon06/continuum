"""Reproduce the separately approved recovery-guidance directory trial."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from continuum.codec import canonical
from experiments.live.native_workspace import digest, preview, run_cli

SOURCE = 'experiments/live/experimental_runtime.py'
REQUEST = (
    'Improve the private manual_recovery guidance returned by status --recovery. '
    'When the checkpoint is verified, tell the operator to review the verified checkpoint, '
    'match the exact Thread and terminal Turn, and inspect preserved changes before manual continuation. '
    'When there is no verified checkpoint, tell the operator to resolve any uncertain effects before '
    'manual continuation. Use the literal phrases "review the verified checkpoint" and '
    '"resolve any uncertain effects" in their respective guidance. Do not imply any automatic '
    'continuation or grant authority. Keep the existing status output keys and guards. '
    'Only the runtime source needs to change. Do not modify verification tests or support code.'
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-approved', action='store_true', required=True)
    parser.add_argument('--db', type=Path, required=True)
    args = parser.parse_args()
    if args.db.exists():
        parser.error('use a new private experiment database')
    options = SimpleNamespace(
        db=str(args.db), request=REQUEST, model='gpt-6.2-sol', effort='default', seconds=180, max_turns=2,
        experimental_change_dir=['experiments/live'], change=None, context=['continuum/lifecycle.py'],
        require_text=[SOURCE + '=review the verified checkpoint', SOURCE + '=resolve any uncertain effects'],
        test='test_experimental_runtime.py', min_tests=14, preview=False, approve=None,
        experimental_continuity=False, task_ttl_seconds=None, allow_quota_read=False, allow_canary=False,
    )
    spec = preview(options, approved_directory_trial=True)
    options.approve = digest(canonical(spec).encode())
    result = run_cli(options, approved_directory_trial=True)
    print(json.dumps(result, indent=2))
    return int(result['state'] != 'completed')


if __name__ == '__main__':
    raise SystemExit(main())
