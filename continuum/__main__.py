"""Explicit local commands, not a live agent launcher."""
import argparse
import json
import sqlite3
import sys

from .demo import run_demo
from .lifecycle import ContractError
from .operator import OfflineOperator
from .packaging import PLATFORMS, build_bundle, inspect_bundle, setup_status
from .store import OfflineTaskStore


def main(argv=None):
    parser = argparse.ArgumentParser(description='Continuum — offline simulation only')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('demo', help='run synthetic scenarios in temporary databases')
    for name in ('package', 'bundle-status', 'setup-status'):
        p = sub.add_parser(name, help='offline packaging and advisory diagnostics')
        p.add_argument('--provider', choices=tuple(PLATFORMS), required=True)
        if name == 'package':
            p.add_argument('--root', default='.')
            p.add_argument('--output', required=True)
        elif name == 'bundle-status':
            p.add_argument('--bundle', required=True)
        else:
            p.add_argument('--cli-version')
    for name in ('status', 'history', 'cancel'):
        p = sub.add_parser(name)
        p.add_argument('--db', required=True, help='existing private simulation database')
        p.add_argument('--task', required=True)
        p.add_argument('--generation', required=True, type=int)
        if name == 'cancel':
            p.add_argument('--revision', required=True, type=int)
            p.add_argument('--at', required=True, type=int, help='simulated UTC epoch seconds')
            p.add_argument('--confirm', action='store_true', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            result = run_demo()
        elif args.command == 'package':
            result = build_bundle(args.root, args.provider, args.output)
        elif args.command == 'bundle-status':
            result = inspect_bundle(args.bundle, args.provider)
        elif args.command == 'setup-status':
            result = setup_status(args.provider, cli_version=args.cli_version)
        else:
            store = OfflineTaskStore(args.db, existing_only=True)
            try:
                operator = OfflineOperator(store)
                if args.command == 'cancel':
                    result = operator.cancel(args.task, args.generation, expected_revision=args.revision,
                                             at=args.at, confirmed=args.confirm)
                else:
                    result = getattr(operator, args.command)(args.task, args.generation)
            finally:
                store.close()
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (ContractError, OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        # Avoid echoing user-provided refs or raw database errors.
        print('Continuum: offline operation rejected or state unavailable.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
