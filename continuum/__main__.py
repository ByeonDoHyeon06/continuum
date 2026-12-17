"""Explicit local operator commands and the opt-in Codex experimental entry point."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
import sqlite3
import sys

from . import __version__
from .demo import run_demo
from .lifecycle import ContractError, MVP_REGISTRATION_PROVIDER, is_experimental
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
                  user_systemd=manager if manager in ('running', 'degraded') else 'unavailable',
                  local_tools={name: shutil.which(name) is not None
                               for name in ('codex', 'git', 'mount', 'sh', 'systemctl', 'systemd-run', 'unshare')})
    return result


def experimental_runtime():
    try:
        from .runtime import experimental_runtime as runtime
    except ImportError as exc:
        raise ContractError('Codex runtime is not installed') from exc
    return runtime


def main(argv=None):
    parser = argparse.ArgumentParser(prog='continuum', description='Local Codex task execution and recovery')
    parser.add_argument('--version', action='version', version='%(prog)s ' + __version__)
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
        p.add_argument('--db', help='private Continuum database (default: local state)')
        p.add_argument('--task', required=name != 'status')
        p.add_argument('--generation', type=int)
        if name == 'status':
            p.add_argument('--recovery', action='store_true', help='show private experimental manual recovery information')
        if name == 'cancel':
            p.add_argument('--revision', type=int)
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
    experimental = sub.add_parser('run', help='explicit foreground Codex experimental execution')
    for field in ('db', 'task', 'request-file', 'workspace', 'target', 'model', 'effort'):
        experimental.add_argument('--' + field, required=True)
    experimental.add_argument('--require-text', action='append', required=True)
    experimental.add_argument('--seconds', type=int, default=120)
    experimental.add_argument('--experimental', action='store_true', required=True)
    experimental.add_argument('--confirm', action='store_true', required=True)
    native = sub.add_parser('run-native', help='preview or run one managed native Codex task')
    native.add_argument('request')
    native.add_argument('--db')
    native.add_argument('--profile', metavar='TOML', help='explicit project task defaults and ceilings')
    scope = native.add_mutually_exclusive_group()
    scope.add_argument('--change', action='append', metavar='FILE')
    scope.add_argument('--experimental-change-dir', action='append', metavar='DIRECTORY')
    native.add_argument('--context', action='append', default=[], metavar='COMMITTED_FILE')
    native.add_argument('--require-text', action='append', required=True, metavar='FILE=TEXT')
    native.add_argument('--test', metavar='TEST_FILE')
    native.add_argument('--verification-support', action='append', default=[], metavar='COMMITTED_FILE',
                        help='protect a verifier dependency outside tests/ (repeatable)')
    native.add_argument('--min-tests', type=int)
    native.add_argument('--model')
    native.add_argument('--effort')
    native.add_argument('--seconds', type=int)
    native.add_argument('--max-turns', type=int, choices=(1, 2))
    native.add_argument('--observe-on-limit', action='store_true',
                        help='opt in to one initial and one scheduled account read after a natural limit')
    native.add_argument('--experimental-continuity', action='store_true')
    native.add_argument('--activate-continuity-observation', action='store_true')
    native.add_argument('--task-ttl-seconds', type=int)
    native.add_argument('--allow-quota-read', action='store_true')
    native.add_argument('--allow-initial-quota-read', action='store_true')
    native.add_argument('--allow-canary', action='store_true')
    approve = native.add_mutually_exclusive_group()
    approve.add_argument('--preview', action='store_true')
    approve.add_argument('--approve', metavar='PREVIEW_DIGEST')
    canary = sub.add_parser('canary-approval', help='preview or record separate local consent before an Advisory read')
    canary.add_argument('--db', help='private Continuum database (default: local state)')
    canary.add_argument('--task', required=True)
    canary.add_argument('--generation', type=int, default=1)
    canary.add_argument('--revision', type=int, help='exact booking revision (default: current booking)')
    canary.add_argument('--seconds', required=True, type=int, help='maximum resumed execution seconds')
    expiry = canary.add_mutually_exclusive_group(required=True)
    expiry.add_argument('--expires-at', type=int, help='approval expiry as UTC Unix seconds')
    expiry.add_argument('--valid-after-read', type=int, metavar='SECONDS',
                        help='approval lifetime measured from the booked observation time')
    approve = canary.add_mutually_exclusive_group(required=True)
    approve.add_argument('--preview', action='store_true')
    approve.add_argument('--approve', metavar='PREVIEW_DIGEST')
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
        elif args.command == 'run-native':
            try:
                from .runtime import native_workspace
                from .runtime.protocol import TrialError
            except ImportError as exc:
                raise ContractError('native workspace preflight refused') from exc
            try:
                result = native_workspace.run_cli(args)
            except TrialError as exc:
                raise ContractError(str(exc)) from exc
            except RuntimeError as exc:
                raise ContractError('native workspace preflight refused') from exc
        else:
            default = args.db is None
            if default:
                args.db = str(experimental_runtime().default_database())
            if default and args.command == 'status' and args.task is None and not Path(args.db).exists():
                result = {'mode': 'codex-local', 'tasks': []}
            else:
                store = OfflineTaskStore(args.db, existing_only=args.command not in ('register', 'run'))
                try:
                    result = task_command(store, args)
                finally:
                    store.close()
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return int(args.command in ('run', 'run-native') and result['state'] in ('blocked', 'failed', 'rejected'))
    except (ContractError, OSError, sqlite3.Error, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        # Avoid echoing user-provided refs or raw database errors.
        message = ('experimental execution rejected or state unavailable.' if args.command in ('run', 'run-native')
                   else 'offline operation rejected or state unavailable.')
        reason = str(exc) if isinstance(exc, ContractError) else ''
        if re.fullmatch(r'[a-z][a-z0-9-]{1,95}', reason):
            message = reason
        print('Continuum: ' + message, file=sys.stderr)
        return 1


def task_command(store, args):
    now = int(time.time())
    registry = MvpOperator(store)
    if args.command == 'run':
        try:
            return experimental_runtime().run_cli(store, args, Path(args.db).absolute())
        except RuntimeError as exc:
            raise ContractError('experimental execution preflight refused') from exc
    if args.command == 'register':
        return registry.register(args.task, args.generation, args.request_file, args.workspace,
                                 args.expires_in, now=now, confirmed=args.confirm)
    if args.command == 'cleanup':
        return registry.cleanup(now=now, confirmed=args.confirm)
    if args.command == 'canary-approval':
        from .runtime.native_canary import operator_approval

        task = store.get(args.task, args.generation)
        return operator_approval(store, task, revision=args.revision, seconds=args.seconds,
                                 expires_at=args.expires_at, valid_after_read=args.valid_after_read, confirmation=args.approve)
    if args.command == 'status' and args.task is None and args.generation is None:
        if args.recovery:
            raise ContractError('private recovery requires an exact experimental task')
        result = registry.listing(now=now)
        tasks = store.experimental_inventory()
        if tasks:
            runtime = experimental_runtime()
            result['tasks'].extend(runtime.operator_status(store, store.get(*task), database=Path(args.db).absolute())
                                   for task in tasks)
            result['mode'] = 'codex-local'
        return result
    if args.task is None:
        raise ContractError('a task identifier is required')
    task = store.get(args.task, args.generation if args.generation is not None else 1)
    if args.generation is None and not is_experimental(task):
        raise ContractError('generation is required for this task')
    if is_experimental(task):
        try:
            return experimental_runtime().operator_command(store, task, args, Path(args.db).absolute())
        except RuntimeError as exc:
            raise ContractError('experimental operator action refused') from exc
    if getattr(args, 'recovery', False):
        raise ContractError('private recovery requires an exact experimental task')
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
