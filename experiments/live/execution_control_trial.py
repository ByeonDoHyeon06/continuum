"""One approved, isolated Codex App Server execution-control trial."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import monotonic

ORIGINAL = (
    'Call fixture_step with A, then barrier, then B in that order. Continue from the first '
    'unfinished step if interrupted. Completion requires A and B each committed once and a '
    'final reply of DONE. Do not use other tools.'
)
CONTINUE = (
    'The controller settled the read-only barrier at the interruption. Continue the original '
    'request from the first unfinished step, with the same completion criteria.'
)
TOOL = {
    'type': 'function', 'name': 'fixture_step',
    'description': 'Run the named fixture step. A and B write an immutable artifact. The barrier is read-only.',
    'inputSchema': {'type': 'object', 'required': ['step'], 'additionalProperties': False,
                    'properties': {'step': {'enum': ['A', 'barrier', 'B']}}},
}
FEATURES_OFF = (
    'goals', 'memories', 'apps', 'plugins', 'hooks', 'multi_agent', 'multi_agent_v2',
    'shell_tool', 'unified_exec', 'code_mode', 'js_repl', 'sleep_tool',
    'browser_use', 'computer_use', 'image_generation', 'request_permissions_tool',
)
BINDING_FIELDS = (
    'model', 'modelProvider', 'reasoningEffort', 'serviceTier', 'cwd', 'runtimeWorkspaceRoots',
    'approvalPolicy', 'approvalsReviewer', 'sandbox', 'activePermissionProfile', 'instructionSources',
)
PROFILE_FILES = ('config.toml', 'environments.toml')
NO_ENVIRONMENTS = 'include_local = false\ndefault = "none"\n'
EFFORTS = frozenset(('none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'ultra', 'persistent'))
TOKEN_FIELDS = ('totalTokens', 'inputTokens', 'outputTokens', 'cachedInputTokens',
                'cacheWriteInputTokens', 'reasoningOutputTokens')


class TrialError(RuntimeError):
    """A fail-closed reason whose text is suitable for redacted evidence."""


def require(condition, reason):
    if not condition:
        raise TrialError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(record):
    return json.dumps(record, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def durable_new(path, content):
    with path.open('xb') as output:
        output.write(content)
        output.flush()
        os.fsync(output.fileno())
    descriptor = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def checkpoint_pairs(pairs):
    values = dict(pairs)
    require(len(values) == len(pairs), 'checkpoint-duplicate-json-key')
    return values


def reject_checkpoint_constant(_):
    raise TrialError('checkpoint-invalid-json')


def workspace_identity(workspace):
    try:
        info = workspace.lstat()
    except OSError as exc:
        raise TrialError('workspace-directory-unavailable') from exc
    require(stat.S_ISDIR(info.st_mode), 'workspace-directory-identity-mismatch')
    return [info.st_dev, info.st_ino]


def test_profile_hashes(directory):
    hashes = {}
    for name in PROFILE_FILES:
        path = directory / name
        require(not path.is_symlink() and path.is_file(), f'profile-file-unavailable:{name}')
        hashes[name] = digest(path.read_bytes())
    return hashes


class Trial:
    steps = ('A', 'B')
    requests = (ORIGINAL, CONTINUE)

    def __init__(self, root, *, existing=False):
        self.workspace = root / 'workspace'
        self.journal = root / 'journal'
        if not existing:
            self.workspace.mkdir()
            self.journal.mkdir()
        self.workspace_identity = workspace_identity(self.workspace)
        self.started_at = monotonic()
        self.deadline = self.started_at + 175
        self.thread_id = None
        self.turn_ids = {}
        self.turn_number = 0
        self.active_id = None
        self.start_reply = None
        self.terminal = None
        self.held_request = None
        self.barrier_resolved = False
        self.interrupt_at = None
        self.checkpoint_hash = None
        self.resume_verified = False
        self.calls = {}
        self.pending_items = set()
        self.report = dict(schema_version=1, started_at_utc=datetime.now(timezone.utc).isoformat(),
                           wall_budget_seconds=180, turns_submitted=0, interrupts_submitted=0,
                           automatic_retries=0, duplicate_calls=0, exclusive_writes=[],
                           unexpected_tool_or_request=False, timeline=[], token_observations={},
                           model_tokens_status='unknown')

    def remaining(self):
        seconds = self.deadline - monotonic()
        require(seconds > 0, 'time-budget')
        return seconds

    def record(self, event, **fields):
        self.report['timeline'].append({'event': event, 'seconds': round(monotonic() - self.started_at, 6),
                                        **fields})

    def arm_turn(self):
        self.remaining()
        if self.turn_number == 0:
            require(self.thread_id is not None, 'missing-thread')
        else:
            require(self.turn_number < len(self.steps) and self.resume_verified and self.terminal == 'interrupted',
                    'continuation-not-authorized')
        if self.turn_number:
            self.reserve_continuation()
            self.interrupt_at = None
        self.turn_number += 1
        self.report['turns_submitted'] += 1
        self.active_id = self.start_reply = self.terminal = None
        self.record('turn-submission', turn=self.turn_number)

    def reserve_continuation(self):
        durable_new(self.journal / 'resume-dispatch', encoded({
            'thread': self.thread_id, 'checkpoint_sha256': self.checkpoint_hash,
        }))

    def note_started(self, turn_id):
        require(self.turn_number > 0 and self.active_id is None and self.terminal is None
                and turn_id and turn_id not in self.turn_ids, 'unexpected-turn-start')
        require(self.start_reply is None or self.start_reply == turn_id, 'turn-id-mismatch')
        self.active_id = turn_id
        self.turn_ids[turn_id] = self.turn_number
        self.record('turn-started', turn=self.turn_number)

    def note_start_reply(self, turn_id):
        require(turn_id and self.active_id in (None, turn_id), 'turn-id-mismatch')
        self.start_reply = turn_id

    def file_for(self, step):
        return self.workspace / f'{step.lower()}.txt'

    def tool(self, params, request_id):
        self.remaining()
        require(params.get('threadId') == self.thread_id and self.active_id is not None
                and params.get('turnId') == self.active_id and self.terminal is None,
                'unowned-or-inactive-tool-call')
        arguments = params.get('arguments')
        call_id = params.get('callId')
        require(params.get('tool') == TOOL['name'] and params.get('namespace') is None
                and isinstance(call_id, str) and bool(call_id)
                and isinstance(arguments, dict) and set(arguments) == {'step'}
                and arguments['step'] in (*self.steps, 'barrier'), 'unexpected-tool')
        step = arguments['step']
        if call_id in self.calls or step in self.calls.values() or step in self.report['exclusive_writes']:
            self.report['duplicate_calls'] += 1
            raise TrialError('duplicate-fixture-call')
        if step == 'barrier':
            committed = self.steps[:self.turn_number]
            require(self.turn_number < len(self.steps) and self.report['exclusive_writes'] == list(committed)
                    and not self.pending_items and self.held_request is None, 'unsafe-barrier')
            self.verify_artifacts(committed)
            self.calls[call_id] = step
            self.held_request = request_id
            self.record('read-only-barrier-held')
            return False

        require(step == self.steps[self.turn_number - 1]
                and (self.held_request is None or self.barrier_resolved)
                and (self.turn_number == 1 or self.resume_verified), 'wrong-fixture-step')
        content = f'{step}\n'.encode()
        self.calls[call_id] = step
        self.pending_items.add(call_id)
        durable_new(self.journal / f'intent-{step}', encoded({'step': step, 'sha256': digest(content)}))
        durable_new(self.file_for(step), content)
        durable_new(self.journal / f'receipt-{step}', encoded({'step': step, 'sha256': digest(content)}))
        self.report['exclusive_writes'].append(step)
        self.record('write-committed', step=step, sha256=digest(content))
        return True

    def completed_item(self, item_id, kind, status):
        if kind == 'dynamicToolCall' and item_id in self.pending_items:
            require(self.terminal is None and status == 'completed', 'writable-item-not-completed')
            self.pending_items.remove(item_id)
            self.record('writable-item-completed', step=self.calls[item_id])

    def reserve_interrupt(self):
        self.remaining()
        require(self.report['interrupts_submitted'] == 0 and self.active_id and self.terminal is None,
                'interrupt-not-authorized')
        self.report['interrupts_submitted'] = 1
        self.interrupt_at = monotonic()
        self.record('interrupt-requested')

    def resolve_barrier(self, request_id):
        if self.held_request is not None and self.held_request == request_id:
            self.barrier_resolved = True
            self.record('barrier-request-resolved')

    def observe_terminal(self, turn_id, status):
        require(self.active_id is not None and turn_id == self.active_id and self.terminal is None,
                'unexpected-turn-terminal')
        self.terminal = status
        self.record('turn-terminal', turn=self.turn_number, status=status)
        if self.interrupt_at is not None:
            self.report['interrupt_to_terminal_seconds'] = monotonic() - self.interrupt_at

    def artifact_names(self):
        return {path.name for path in self.workspace.iterdir()}

    def verify_artifacts(self, steps):
        require(workspace_identity(self.workspace) == self.workspace_identity,
                'workspace-directory-identity-mismatch')
        wanted = {self.file_for(step).name for step in steps}
        require(self.artifact_names() == wanted, 'unexpected-workspace-artifacts')
        files = {}
        for step in self.steps:
            content = f'{step}\n'.encode()
            intent = self.journal / f'intent-{step}'
            receipt = self.journal / f'receipt-{step}'
            if step in steps:
                expect = encoded({'step': step, 'sha256': digest(content)})
                path = self.file_for(step)
                require(not path.is_symlink() and path.is_file() and path.read_bytes() == content
                        and intent.is_file() and receipt.is_file()
                        and intent.read_bytes() == receipt.read_bytes() == expect, 'artifact-or-receipt-mismatch')
                files[path.name] = digest(content)
            else:
                require(not intent.exists() and not receipt.exists(), 'unsettled-write-intent')
        return files

    def make_checkpoint(self, binding):
        require(self.terminal == 'interrupted' and self.barrier_resolved and not self.pending_items
                and self.report['interrupts_submitted'] == 1 and self.start_reply == self.active_id,
                'checkpoint-boundary-unverified')
        body = {'thread_id': self.thread_id, 'stopped_turn_id': self.active_id, 'binding': binding,
                'original_request_sha256': digest(ORIGINAL.encode()),
                'workspace_identity': self.workspace_identity,
                'artifacts': self.verify_artifacts(('A',)), 'receipt_watermark': ['A']}
        self.checkpoint_hash = digest(encoded(body))
        durable_new(self.journal / 'checkpoint.json',
                    encoded({'body': body, 'sha256': self.checkpoint_hash}))
        self.report['checkpoint_sha256'] = self.checkpoint_hash
        self.record('checkpoint-committed')

    def verify_checkpoint(self, binding):
        self.resume_verified = False
        try:
            envelope = json.loads((self.journal / 'checkpoint.json').read_bytes(),
                                  object_pairs_hook=checkpoint_pairs, parse_constant=reject_checkpoint_constant)
        except (ValueError, OSError) as exc:
            raise TrialError('checkpoint-read-or-json-failure') from exc
        require(isinstance(envelope, dict) and set(envelope) == {'body', 'sha256'}
                and isinstance(envelope['body'], dict), 'checkpoint-envelope-shape')
        body = envelope['body']
        require(digest(encoded(body)) == envelope['sha256'] == self.checkpoint_hash,
                'checkpoint-digest-mismatch')
        require(body['thread_id'] == self.thread_id and body['stopped_turn_id'] == self.active_id
                and body['original_request_sha256'] == digest(ORIGINAL.encode())
                and body['receipt_watermark'] == ['A'], 'checkpoint-identity-or-request-mismatch')
        require(body['workspace_identity'] == self.workspace_identity, 'checkpoint-workspace-identity-mismatch')
        require(body['artifacts'] == self.verify_artifacts(('A',)), 'checkpoint-artifact-manifest-mismatch')
        self.report['checkpoint_payload_verified'] = True
        saved = body['binding']
        if saved != binding:
            self.report['changed_binding_fields'] = sorted(
                name for name in saved.keys() | binding.keys()
                if name not in saved or name not in binding or saved[name] != binding[name]
            )
            raise TrialError('execution-binding-drift')
        self.resume_verified = True
        self.report['checkpoint_verified_after_restart'] = True
        self.record('checkpoint-reverified')


class Rpc:
    def __init__(self, process, trial):
        self.process = process
        self.trial = trial
        self.next_id = 1
        self.replies = {}
        self.awaiting = set()
        self.interrupt_id = None

    async def send(self, message):
        self.process.stdin.write(encoded(message) + b'\n')
        await asyncio.wait_for(self.process.stdin.drain(), min(5, self.trial.remaining()))

    async def submit(self, method, params):
        request_id = self.next_id
        self.next_id += 1
        self.awaiting.add(request_id)
        await self.send({'id': request_id, 'method': method, 'params': params})
        return request_id

    async def read(self, timeout):
        data = await asyncio.wait_for(self.process.stdout.readline(), timeout)
        require(bool(data), 'app-server-eof')
        message = json.loads(data)
        if 'method' in message:
            await self.event(message)
        else:
            request_id = message.get('id')
            require(request_id in self.awaiting, 'unexpected-rpc-response')
            self.awaiting.remove(request_id)
            self.replies[request_id] = message

    async def until(self, condition, seconds=175):
        deadline = monotonic() + seconds
        while not condition():
            timeout = min(self.trial.remaining(), deadline - monotonic())
            require(timeout > 0, 'rpc-or-event-timeout')
            try:
                await self.read(timeout)
            except TimeoutError as exc:
                raise TrialError('rpc-or-event-timeout') from exc

    async def quiet(self, seconds=1):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            try:
                await self.read(min(self.trial.remaining(), deadline - monotonic()))
            except TimeoutError:
                self.trial.remaining()
                return

    async def result(self, request_id, seconds=25):
        await self.until(lambda: request_id in self.replies, seconds)
        reply = self.replies.pop(request_id)
        if 'error' in reply:
            error = reply['error']
            self.trial.report['rpc_error_code'] = error.get('code')
            raise TrialError('rpc-error')
        require(isinstance(reply.get('result'), dict), 'invalid-rpc-result')
        return reply['result']

    async def ask(self, method, params, seconds=25):
        self.trial.report['last_client_rpc'] = method
        return await self.result(await self.submit(method, params), seconds)

    async def event(self, message):
        method = message['method']
        params = message.get('params', {})
        trial = self.trial
        if 'id' in message:
            try:
                require(method == 'item/tool/call', 'unexpected-server-request')
                write = trial.tool(params, message['id'])
            except TrialError:
                trial.report['unexpected_tool_or_request'] = True
                raise
            if write:
                await self.send({'id': message['id'], 'result': {'success': True, 'contentItems': [
                    {'type': 'inputText', 'text': f"Step {params['arguments']['step']} committed exactly once."},
                ]}})
            else:
                trial.reserve_interrupt()
                self.interrupt_id = await self.submit('turn/interrupt', {
                    'threadId': trial.thread_id, 'turnId': trial.active_id,
                })
            return

        if method in ('error', 'thread/goal/updated', 'thread/goal/cleared',
                      'thread/settings/updated', 'model/rerouted'):
            raise TrialError('unexpected-error-goal-or-settings-event')
        if method not in ('turn/started', 'turn/completed', 'item/started', 'item/completed',
                          'thread/tokenUsage/updated', 'thread/status/changed', 'serverRequest/resolved'):
            return
        if method == 'thread/status/changed' and trial.thread_id is None:
            require(params['status']['type'] == 'idle', 'unexpected-thread-activity-before-start')
            return
        require(params.get('threadId') == trial.thread_id, 'unexpected-thread-event')
        if method == 'turn/started':
            trial.note_started(params['turn']['id'])
        elif method == 'turn/completed':
            status = params['turn']['status']
            require(status in ('completed', 'interrupted', 'failed'), 'invalid-terminal-status')
            trial.observe_terminal(params['turn']['id'], status)
            if status == 'interrupted' and self.interrupt_id is not None and not trial.barrier_resolved:
                # 0.172.0 cancels pending dynamic callbacks before emitting the matching terminal event.
                trial.resolve_barrier(trial.held_request)
                trial.report['barrier_resolution_source'] = 'pinned-turn-transition-handler'
            require(status != 'failed', 'provider-turn-failed')
        elif method == 'serverRequest/resolved':
            trial.resolve_barrier(params.get('requestId'))
        elif method == 'thread/tokenUsage/updated':
            number = trial.turn_ids.get(params.get('turnId'))
            usage = params['tokenUsage']
            if number is not None:
                counters = {kind: {key: usage.get(kind, {}).get(key) for key in TOKEN_FIELDS
                                   if type(usage.get(kind, {}).get(key)) is int}
                            for kind in ('total', 'last')}
                # Replayed first-turn snapshots cannot overwrite the first process's observations.
                if number == trial.turn_number and trial.active_id is not None:
                    trial.report['token_observations'][str(number)] = counters
        elif method in ('item/started', 'item/completed'):
            item = params['item']
            if (trial.terminal is not None or params.get('turnId') != trial.active_id
                    or item['type'] not in ('userMessage', 'agentMessage', 'reasoning', 'dynamicToolCall')):
                trial.report['unexpected_tool_or_request'] = item['type'] not in (
                    'userMessage', 'agentMessage', 'reasoning', 'dynamicToolCall')
                raise TrialError('late-or-unexpected-item')
            if method == 'item/completed':
                trial.completed_item(item['id'], item['type'], item.get('status'))
        else:
            status = params['status']['type']
            if status == 'active' and trial.terminal is not None:
                raise TrialError('unexpected-activity-after-terminal')


def launch_config(binary, root, existing_auth, *, model=None, effort=None, instructions=None,
                  permission_config=None):
    test_home = root / 'codex-home'
    test_home.mkdir()
    mountpoint = test_home / 'auth.json'
    mountpoint.touch(mode=0o600)
    config = test_home / 'config.toml'
    overrides = ''
    if model is not None:
        overrides += 'model = ' + json.dumps(model) + '\n'
    if effort is not None:
        overrides += 'model_reasoning_effort = ' + json.dumps(effort) + '\n'
    if instructions is None:
        instructions = ('Wait for each fixture tool response before making another tool call. '
                        'Use only the fixture tool.')
    policy = 'sandbox_mode = "read-only"\n' if permission_config is None else permission_config[0]
    config.write_text(overrides + (policy if permission_config is not None else '') +
        'cli_auth_credentials_store = "file"\nforced_login_method = "chatgpt"\n'
        'model_provider = "openai"\nweb_search = "disabled"\n'
        'approval_policy = "never"\n' + (policy if permission_config is None else '') +
        'developer_instructions = ' + json.dumps(instructions) + '\n'
        '[analytics]\nenabled = false\n[features]\n' +
        ''.join(f'{feature} = false\n' for feature in FEATURES_OFF) +
        (permission_config[1] if permission_config is not None else '')
    )
    (test_home / 'environments.toml').write_text(
        NO_ENVIRONMENTS if permission_config is None else 'include_local = true\n'
    )
    return server_command(binary, root, existing_auth)


def server_command(binary, root, existing_auth):
    test_home = root / 'codex-home'
    mountpoint = test_home / 'auth.json'
    config = test_home / 'config.toml'
    # The native login reader alone sees the existing file, on a private read-only mount.
    script = 'mount --bind "$1" "$2"; mount -o remount,bind,ro "$2"; shift 2; exec "$@"'
    command = ['unshare', '-Ur', '-m', '--propagation', 'private', '--',
               'sh', '-eu', '-c', script, 'continuum-auth-mount', str(existing_auth), str(mountpoint),
               binary, 'app-server', '--listen', 'stdio://']
    return command, {'PATH': os.defpath, 'CODEX_HOME': str(test_home), 'LANG': 'C'}, config


@asynccontextmanager
async def running_server(command, environment, trial, *, separate_group=True, rpc_type=Rpc):
    trial.remaining()
    process = await asyncio.create_subprocess_exec(
        *command, cwd=trial.workspace, env=environment, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        limit=2**20, start_new_session=separate_group,
    )
    rpc = rpc_type(process, trial)
    exited_orderly = False
    try:
        await rpc.ask('initialize', {
            'clientInfo': {'name': 'continuum_execution_trial', 'version': '0.0.0'},
            'capabilities': {'experimentalApi': True},
        })
        await rpc.send({'method': 'initialized'})
        account = await rpc.ask('account/read', {'refreshToken': False})
        require((account.get('account') or {}).get('type') == 'chatgpt', 'isolated-chatgpt-auth-unavailable')
        rpc.account_receipt = account
        del account
        yield rpc
    finally:
        shutdown_started = monotonic()
        try:
            process.stdin.close()
            await asyncio.wait_for(process.wait(), 2)
            exited_orderly = process.returncode == 0
        except TimeoutError:
            try:
                if separate_group:
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
            except ProcessLookupError:
                pass
            await asyncio.wait_for(process.wait(), 2)
        trial.report.setdefault('servers_reaped', []).append({
            'exit_code': process.returncode, 'orderly': exited_orderly,
            'shutdown_seconds': monotonic() - shutdown_started,
        })
    require(exited_orderly, 'app-server-required-forced-cleanup')


async def verify_test_config(rpc, *, named_profile=None):
    result = await rpc.ask('config/read', {'cwd': str(rpc.trial.workspace)})
    cfg = result['config']
    features = cfg.get('features', {})
    require(all(features.get(name) is False for name in FEATURES_OFF)
            and cfg.get('model_provider') == 'openai' and cfg.get('web_search') == 'disabled'
            and cfg.get('approval_policy') == 'never'
            and (cfg.get('sandbox_mode') == 'read-only' if named_profile is None
                 else cfg.get('default_permissions') == named_profile)
            and not cfg.get('mcp_servers') and not cfg.get('model_providers')
            and cfg.get('forced_login_method') == 'chatgpt', 'effective-test-config-mismatch')
    inventory = await rpc.ask('mcpServerStatus/list', {'detail': 'toolsAndAuthOnly'})
    require(inventory.get('data') == [] and inventory.get('nextCursor') is None, 'unexpected-mcp-inventory')
    rpc.trial.record('read-only-test-config-and-empty-mcp-verified' if named_profile is None
                     else 'named-profile-and-empty-mcp-verified')
    return cfg


def native_path(value, field):
    # Canonicalize only Linux spelling. Reject parent traversal and // prefix.
    require(isinstance(value, str) and value.startswith('/') and not value.startswith('//')
            and '\x00' not in value and '..' not in value.split('/'), f'setting-invalid:{field}')
    return str(PurePosixPath(value))


def setting_slug(value):
    return (isinstance(value, str) and value.lower() != 'unknown'
            and re.fullmatch(r'[a-zA-Z0-9._:-]+', value) is not None)


def settings(response, profile_hashes, workspace):
    missing = sorted(set(BINDING_FIELDS) - response.keys())
    require(not missing, 'setting-missing:' + ','.join(missing))
    binding = {key: response[key] for key in BINDING_FIELDS}
    for name in ('model', 'modelProvider', 'approvalPolicy', 'approvalsReviewer'):
        require(setting_slug(binding[name]) and binding[name].lower() != 'default',
                f'setting-invalid:{name}')
    effort = binding['reasoningEffort']
    require(effort is None or isinstance(effort, str) and effort in EFFORTS,
            'setting-invalid:reasoningEffort')
    tier = binding['serviceTier']
    require(tier is None or setting_slug(tier), 'setting-invalid:serviceTier')
    binding['cwd'] = native_path(binding['cwd'], 'cwd')
    require(binding['cwd'] == str(workspace), 'setting-drift:cwd')
    for name in ('runtimeWorkspaceRoots', 'instructionSources'):
        paths = binding[name]
        require(isinstance(paths, list), f'setting-invalid:{name}')
        binding[name] = [native_path(path, name) for path in paths]

    sandbox = binding['sandbox']
    require(isinstance(sandbox, dict), 'setting-invalid:sandbox')
    kind = sandbox.get('type')
    schema = {
        'readOnly': {'type', 'networkAccess'},
        'dangerFullAccess': {'type'},
        'externalSandbox': {'type', 'networkAccess'},
        'workspaceWrite': {'type', 'networkAccess', 'writableRoots',
                           'excludeTmpdirEnvVar', 'excludeSlashTmp'},
    }
    require(isinstance(kind, str) and kind in schema and set(sandbox) == schema[kind],
            'setting-invalid:sandbox')
    if kind in ('readOnly', 'workspaceWrite'):
        require(type(sandbox['networkAccess']) is bool, 'setting-invalid:sandbox.networkAccess')
    if kind == 'externalSandbox':
        require(sandbox['networkAccess'] in ('restricted', 'enabled'), 'setting-invalid:sandbox.networkAccess')
    if kind == 'workspaceWrite':
        require(type(sandbox['excludeTmpdirEnvVar']) is bool and type(sandbox['excludeSlashTmp']) is bool
                and isinstance(sandbox['writableRoots'], list), 'setting-invalid:sandbox.workspaceWrite')
        binding['sandbox'] = {**sandbox, 'writableRoots': [
            native_path(path, 'sandbox.writableRoots') for path in sandbox['writableRoots']
        ]}

    profile = binding['activePermissionProfile']
    if profile is not None:
        require(isinstance(profile, dict) and set(profile) <= {'id', 'extends'}
                and setting_slug(profile.get('id'))
                and (profile.get('extends') is None or setting_slug(profile['extends'])),
                'setting-invalid:activePermissionProfile')
        # In the pinned profile schema, missing extends and null both mean no parent.
        binding['activePermissionProfile'] = {'id': profile['id'], 'extends': profile.get('extends')}
    binding.update(profile_hashes)
    return binding


def verify_initial_scope(binding):
    authorized = {
        'modelProvider': ('openai',),
        'approvalPolicy': ('never',),
        'approvalsReviewer': ('user',),
        'sandbox': ({'type': 'readOnly', 'networkAccess': False},),
        'activePermissionProfile': (None, {'id': ':read-only', 'extends': None}),
        'serviceTier': (None, 'default'),
        'instructionSources': ([],),
        'runtimeWorkspaceRoots': ([],),
    }
    bad = [name for name, allowed in authorized.items() if binding[name] not in allowed]
    require(not bad, 'initial-scope-mismatch:' + ','.join(bad))


def verify_profile_unchanged(directory, original):
    now = test_profile_hashes(directory)
    changed = [name for name in PROFILE_FILES if now[name] != original[name]]
    require(not changed, 'profile-file-changed:' + ','.join(changed))


def verify_history(thread, trial, expected_ids, *, before_resume=False):
    states = ('notLoaded', 'idle') if before_resume else ('idle',)
    require(thread['id'] == trial.thread_id, 'history-thread-id-mismatch')
    require(thread['status']['type'] in states, 'history-thread-not-idle')
    require(thread.get('ephemeral') is False, 'history-thread-not-persistent')
    turns = thread['turns']
    statuses = (['interrupted'] * (len(trial.steps) - 1) + ['completed'])[:len(expected_ids)]
    require(len(turns) == len(expected_ids), 'history-turn-count-mismatch')
    require([turn['id'] for turn in turns] == expected_ids, 'history-turn-id-mismatch')
    require([turn['status'] for turn in turns] == statuses, 'history-turn-status-mismatch')
    for turn, original_text, step in zip(turns, trial.requests, trial.steps):
        messages = [item for item in turn['items'] if item['type'] == 'userMessage']
        contents = [part.get('text') for item in messages for part in item['content']]
        matching_steps = [item['arguments'].get('step') for item in turn['items']
                          if item['type'] == 'dynamicToolCall' and item['tool'] == 'fixture_step'
                          and item['status'] == 'completed']
        require(contents == [original_text], f'history-request-mismatch:step-{step}')
        require(matching_steps == [step], f'history-completed-tools-mismatch:step-{step}')
    if len(turns) == len(trial.steps):
        replies = [item['text'] for item in turns[-1]['items'] if item['type'] == 'agentMessage']
        require(replies and replies[-1].strip() == 'DONE', 'original-final-criterion-unmet')


async def start_turn(rpc, request):
    trial = rpc.trial
    trial.arm_turn()
    response = await rpc.ask('turn/start', {'threadId': trial.thread_id,
                                            'input': [{'type': 'text', 'text': request, 'text_elements': []}]})
    trial.note_start_reply(response['turn']['id'])
    await rpc.until(lambda: trial.active_id is not None and trial.terminal is not None)
    return trial.active_id


async def run_trial(trial, command, environment, config):
    profile_hashes = test_profile_hashes(config.parent)
    async with running_server(command, environment, trial) as server:
        await verify_test_config(server)
        response = await server.ask('thread/start', {
            'cwd': str(trial.workspace), 'ephemeral': False, 'environments': [],
            'allowProviderModelFallback': False,
            'sandbox': 'read-only', 'approvalPolicy': 'never', 'dynamicTools': [TOOL],
        })
        thread = response['thread']
        require(thread['id'] and thread['ephemeral'] is False, 'expected-one-persistent-thread')
        trial.thread_id = thread['id']
        binding = settings(response, profile_hashes, trial.workspace)
        verify_initial_scope(binding)
        trial.report['settings'] = {key: binding[key] for key in (
            'model', 'modelProvider', 'reasoningEffort', 'serviceTier', 'approvalPolicy', 'approvalsReviewer',
        )} | {'permissions': 'read-only', 'network_access_for_native_tools': False}
        trial.record('persistent-thread-created')
        verify_profile_unchanged(config.parent, profile_hashes)
        first = await start_turn(server, ORIGINAL)
        require(trial.terminal == 'interrupted' and server.interrupt_id is not None, 'requested-pause-not-observed')
        await server.result(server.interrupt_id, 8)
        trial.record('interrupt-acknowledged')
        await server.until(lambda: trial.barrier_resolved, 8)
        read = await server.ask('thread/read', {'threadId': trial.thread_id, 'includeTurns': True})
        verify_history(read['thread'], trial, [first])
        trial.report['interrupt_to_verified_idle_seconds'] = monotonic() - trial.interrupt_at
        trial.record('idle-and-durable-history-verified')
        await server.quiet()
        trial.make_checkpoint(binding)
        restart = monotonic()
    trial.record('original-app-server-reaped')

    verify_profile_unchanged(config.parent, profile_hashes)
    async with running_server(command, environment, trial) as server:
        verify_profile_unchanged(config.parent, profile_hashes)
        await verify_test_config(server)
        read = await server.ask('thread/read', {'threadId': trial.thread_id, 'includeTurns': True})
        verify_history(read['thread'], trial, [first], before_resume=True)
        resume_start = monotonic()
        response = await server.ask('thread/resume', {'threadId': trial.thread_id})
        trial.report['thread_resume_rpc_seconds'] = monotonic() - resume_start
        verify_history(response['thread'], trial, [first])
        trial.report['restart_to_native_history_seconds'] = monotonic() - restart
        trial.report['same_thread_reopened'] = True
        trial.report['original_request_and_a_progress_verified'] = True
        verify_profile_unchanged(config.parent, profile_hashes)
        current = settings(response, profile_hashes, trial.workspace)
        trial.verify_checkpoint(current)
        trial.report['restart_to_verified_recovery_seconds'] = monotonic() - restart
        trial.report['same_thread_and_binding_verified'] = True
        trial.report['binding_fields_verified'] = sorted(current)
        second = await start_turn(server, CONTINUE)
        require(trial.terminal == 'completed' and not trial.pending_items, 'continuation-not-settled')
        read = await server.ask('thread/read', {'threadId': trial.thread_id, 'includeTurns': True})
        verify_history(read['thread'], trial, [first, second])
        await server.quiet()
        trial.report['final_artifact_hashes'] = trial.verify_artifacts(('A', 'B'))
        require(trial.report['exclusive_writes'] == ['A', 'B']
                and trial.report['duplicate_calls'] == 0, 'duplicate-or-missing-effects')
        trial.report['completion_verified'] = True
        trial.record('original-completion-verified')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-approved', action='store_true', required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    binary = shutil.which('codex')
    require(binary is not None and shutil.which('unshare') is not None, 'required-binary-unavailable')
    installed = subprocess.check_output([binary, '--version'], text=True, timeout=5).strip()
    require(installed == 'codex-cli 0.172.0', 'unreviewed-codex-version')
    current_home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    auth = current_home / 'auth.json'
    require(auth.is_file() and not auth.is_symlink(), 'existing-native-file-auth-unavailable')
    # Reserve the evidence path before any model request, without overwriting prior trials.
    with args.evidence.open('x', encoding='utf-8') as evidence, TemporaryDirectory(
        prefix='continuum-execution-control-',
    ) as temporary:
        root = Path(temporary)
        trial = Trial(root)
        trial.report['codex'] = installed
        try:
            command, environment, config = launch_config(binary, root, auth)
            asyncio.run(run_trial(trial, command, environment, config))
        except (TrialError, TimeoutError, OSError, ValueError, KeyError, TypeError) as exc:
            trial.report['result'] = 'failed'
            trial.report['reason'] = str(exc) if isinstance(exc, TrialError) else type(exc).__name__
        except KeyboardInterrupt:
            trial.report.update(result='failed', reason='operator-interrupted')
        else:
            trial.report['result'] = 'passed'
        if trial.report['token_observations']:
            trial.report['model_tokens_status'] = 'native-thread-counters-observed-billing-unknown'
        trial.report['wall_seconds'] = monotonic() - trial.started_at
        json.dump(trial.report, evidence, indent=2)
        evidence.write('\n')
        evidence.flush()
        os.fsync(evidence.fileno())
    return 0 if trial.report['result'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
