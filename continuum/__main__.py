"""Explicit local commands, not a live agent launcher."""
import argparse
import json
import re
import subprocess
import time
import sqlite3
import sys

from .demo import run_demo
from .lifecycle import ContractError, MVP_REGISTRATION_PROVIDER
from .operator import MvpOperator, OfflineOperator
from .packaging import PLATFORMS, build_bundle, inspect_bundle, setup_status
from .store import OfflineTaskStore


def local_codex_status():
    def output(argv):
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            return ''
        return result.stdout.strip()

    version = re.fullmatch(r'codex-cli ([0-9]+\.[0-9]+\.[0-9]+)', output(['codex', '--version']))
    manager = output(['systemctl', '--user', 'is-system-running'])
    result = setup_status('codex')
    result.update(cli_version=version[1] if version else None, cli_version_source='local' if version else 'unknown',
                  cli_compatibility='pinned-version' if version and version[1] == '0.172.0' else 'unknown',
                  user_systemd=manager if manager in ('running', 'degraded') else 'unavailable')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='Continuum — local registration and offline simulation')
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
            p.add_argument('--check-local', action='store_true')
    for name in ('status', 'history', 'cancel'):
        p = sub.add_parser(name)
        p.add_argument('--db', required=True, help='existing private simulation database')
        p.add_argument('--task', required=name != 'status')
        p.add_argument('--generation', required=name != 'status', type=int)
        if name == 'cancel':
            p.add_argument('--revision', required=True, type=int)
            p.add_argument('--at', type=int, help='required only for simulation time')
            p.add_argument('--confirm', action='store_true', required=True)
    register = sub.add_parser('register', help='confirm a private Codex task registration')
    register.add_argument('--db', required=True)
    register.add_argument('--task', required=True)
    register.add_argument('--generation', type=int, default=1)
    register.add_argument('--request-file', required=True)
    register.add_argument('--workspace', required=True)
    register.add_argument('--expires-in', required=True, type=int)
    register.add_argument('--confirm', action='store_true', required=True)
    cleanup = sub.add_parser('cleanup', help='retire Codex registrations and preserve the audit')
    cleanup.add_argument('--db', required=True)
    cleanup.add_argument('--confirm', action='store_true', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            result = run_demo()
        elif args.command == 'package':
            result = build_bundle(args.root, args.provider, args.output)
        elif args.command == 'bundle-status':
            result = inspect_bundle(args.bundle, args.provider)
        elif args.command == 'setup-status':
            if args.check_local:
                if args.provider != 'codex' or args.cli_version is not None:
                    raise ContractError('local check requires Codex without version override')
                result = local_codex_status()
            else:
                result = setup_status(args.provider, cli_version=args.cli_version)
        else:
            store = OfflineTaskStore(args.db, existing_only=args.command != 'register')
            try:
                result = task_command(store, args)
            finally:
                store.close()
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 0
    except (ContractError, OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        # Avoid echoing user-provided refs or raw database errors.
        print('Continuum: offline operation rejected or state unavailable.', file=sys.stderr)
        return 1


def task_command(store, args):
    now = int(time.time())
    registry = MvpOperator(store)
    if args.command == 'register':
        return registry.register(args.task, args.generation, args.request_file, args.workspace,
                                 args.expires_in, now=now, confirmed=args.confirm)
    if args.command == 'cleanup':
        return registry.cleanup(now=now, confirmed=args.confirm)
    if args.command == 'status' and args.task is None and args.generation is None:
        return registry.listing(now=now)
    if args.task is None or args.generation is None:
        raise ContractError('task and generation are required together')
    task = store.get(args.task, args.generation)
    if task.binding and task.binding.provider == MVP_REGISTRATION_PROVIDER:
        if args.command == 'cancel':
            if args.at is not None:
                raise ContractError('manual registration uses local time')
            return registry.cancel(args.task, args.generation, expected_revision=args.revision,
                                   now=now, confirmed=args.confirm)
        return getattr(registry, args.command)(args.task, args.generation, now=now)

    operator = OfflineOperator(store)
    if args.command == 'cancel':
        if args.at is None:
            raise ContractError('simulation requires explicit time')
        return operator.cancel(args.task, args.generation, expected_revision=args.revision,
                               at=args.at, confirmed=args.confirm)
    return getattr(operator, args.command)(args.task, args.generation)


if __name__ == '__main__':
    raise SystemExit(main())
