"""Codex App Server transport and the reviewed local execution binding."""

import asyncio
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import stat
from time import monotonic

from continuum.codex_adapter import MAX_REPLY_BYTES, _constant, _unique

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

CODEX_VERSION = 'codex-cli 0.172.0'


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


class AppServerRPC:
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
        raise TrialError('unexpected-server-event')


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
async def running_server(command, environment, trial, *, separate_group=True, rpc_type=AppServerRPC):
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


def authority_ref(auth):
    info = auth.stat()
    return digest(encoded([info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]))


def native_binary():
    binary = shutil.which('codex')
    require(binary and shutil.which('unshare'), 'required-binary-unavailable')
    return binary


def native_auth():
    auth = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'auth.json'
    require(auth.is_file() and not auth.is_symlink(), 'existing-native-file-auth-unavailable')
    return auth.resolve()


def canary_rejected(reply):
    if reply is None or len(reply) > MAX_REPLY_BYTES:
        return False
    try:
        message = json.loads(reply, object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, RecursionError):
        return False
    error = message.get('error') if type(message) is dict else None
    data = error.get('data') if type(error) is dict else None
    return (type(data) is dict and data.get('codexErrorInfo') == 'usageLimitExceeded'
            and type(error.get('code')) is int and type(error.get('message')) is str
            and set(message) == {'id', 'error'} and type(message['id']) is int and message['id'] == 3)
