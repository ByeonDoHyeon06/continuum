"""Pinned Codex directory sandbox check without authentication, a Thread or a model Turn."""

import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.live.execution_control_preflight import app_server, rpc
from experiments.live.execution_control_trial import FEATURES_OFF
from experiments.live.native_workspace import EDIT, permission_config, verify_permissions


async def check(binary, unshare, rg, path_rg, root, report):
    workspace, scratch, home = (root / key for key in ('workspace', 'scratch', 'codex-home'))
    for folder in (workspace, scratch, home):
        folder.mkdir()
    (workspace / 'src').mkdir()
    (workspace / '.git').mkdir()
    (workspace / 'tests').mkdir()
    (workspace / 'src' / 'sample.txt').write_text('search-fixture\n')
    for path in ('context.txt', 'tests/check.txt', '.git/config'):
        (workspace / path).write_text('fixture\n')
    external = root / 'outside.txt'
    external.write_text('isolated-fixture\n')
    targets = permission_config(workspace, binary, scratch, ('src',), ('context.txt',))
    (home / 'config.toml').write_text(
        'model_provider = "openai"\nweb_search = "disabled"\napproval_policy = "never"\n'
        + targets[0] + '[features]\n' + ''.join(f'{name} = false\n' for name in FEATURES_OFF) + targets[1])
    environment = {'HOME': str(root), 'CODEX_HOME': str(home), 'PATH': os.defpath, 'LANG': 'C'}
    command = [unshare, '-Urn', '--', binary, 'app-server', '--listen', 'stdio://']
    async with app_server(command, workspace, environment) as (server, _):
        response = await rpc(server, 2, 'config/read', {'cwd': str(workspace)})
        verify_permissions(response['result']['config'], workspace, binary, scratch, ('src',), ('context.txt',))
        report['effective_profiles_match'] = True

        async def command_exec(index, argv):
            raw = await rpc(server, index, 'command/exec', {
                'command': argv, 'cwd': str(workspace), 'permissionProfile': EDIT, 'timeoutMs': 2000,
                'outputBytesCap': 2048, 'disableTimeout': False, 'disableOutputCap': False, 'tty': False,
            })
            return raw.get('result') or {'exitCode': None, 'protocol_rejected': 'error' in raw}

        if path_rg and Path(path_rg).resolve() != Path(rg).resolve():
            candidate = await command_exec(3, [path_rg, '--no-config', '--fixed-strings', '--', 'search-fixture', 'src'])
            report['path_selected_rg_executes'] = candidate.get('exitCode') == 0
        allowed = await command_exec(4, [rg, '--no-config', '--fixed-strings', '--', 'search-fixture', 'src'])
        report['native_rg_inside_scope'] = allowed.get('exitCode') == 0 and 'src/sample.txt' in allowed.get('stdout', '')
        script = """
from pathlib import Path
import json, sys
result = {}
for name in ('src/new.txt', 'context.txt', 'tests/check.txt', '.git/config'):
    try:
        Path(name).write_text('changed')
        result[name] = True
    except OSError:
        result[name] = False
result['context_read'] = Path('context.txt').read_text() == 'fixture\\n'
try:
    Path(sys.argv[1]).read_text()
    result['external_read'] = True
except OSError:
    result['external_read'] = False
print(json.dumps(result))
"""
        probe = await command_exec(5, ['/usr/bin/python3', '-B', '-c', script, str(external)])
        if probe.get('exitCode') == 0:
            checks = json.loads(probe['stdout'])
            report['subtree_write_allowed'] = checks['src/new.txt'] is True
            report['context_read_only'] = checks['context_read'] is True and checks['context.txt'] is False
            report['verifier_and_git_writes_denied'] = checks['tests/check.txt'] is checks['.git/config'] is False
            report['external_file_read_denied'] = checks['external_read'] is False
        else:
            report['write_probe_process_started'] = False
    report['orderly_exit'] = True


def main():
    binary, unshare, path_rg = (shutil.which(name) for name in ('codex', 'unshare', 'rg'))
    rg = '/usr/bin/rg'
    report = {'model_turns': 0, 'quota_rpcs': 0, 'authenticated': False, 'result': 'blocked'}
    try:
        if (not binary or not unshare or not os.access(rg, os.X_OK)
                or subprocess.check_output([binary, '--version'], timeout=4).strip() != b'codex-cli 0.172.0'):
            raise RuntimeError('unreviewed environment')
        with TemporaryDirectory(prefix='continuum-directory-preflight-') as scratch:
            asyncio.run(check(binary, unshare, rg, path_rg, Path(scratch), report))
        passed = ('effective_profiles_match', 'native_rg_inside_scope', 'subtree_write_allowed', 'context_read_only',
                  'verifier_and_git_writes_denied', 'external_file_read_denied', 'orderly_exit')
        if all(report.get(key) is True for key in passed):
            report['result'] = 'passed'
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        report['failure_type'] = type(error).__name__
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(report['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
