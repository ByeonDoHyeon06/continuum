"""Reproduce Codex's default-environment selection with no credentials or provider access."""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.live.execution_control_preflight import app_server, rpc
from experiments.live.execution_control_trial import (
    BINDING_FIELDS, FEATURES_OFF, NO_ENVIRONMENTS, TOOL, launch_config, settings,
    test_profile_hashes, verify_profile_unchanged,
)
from experiments.live.native_workspace import EDIT, INSTRUCTIONS, permission_config, verify_permissions


async def check(root, binary, unshare, disable_local):
    root.mkdir()
    home = root / 'codex-home'
    home.mkdir()
    (home / 'config.toml').write_text(
        'model_provider = "openai"\nweb_search = "disabled"\napproval_policy = "never"\n'
        'sandbox_mode = "read-only"\n[features]\n'
        + ''.join(f'{name} = false\n' for name in FEATURES_OFF)
    )
    if disable_local:
        (home / 'environments.toml').write_text(NO_ENVIRONMENTS)
    environment = {'PATH': os.defpath, 'LANG': 'C', 'CODEX_HOME': str(home)}
    command = [unshare, '-Urn', '--', binary, 'app-server', '--listen', 'stdio://']
    async with app_server(command, root, environment) as (server, _):
        start = (await rpc(server, 2, 'thread/start', {
            'cwd': str(root), 'ephemeral': False, 'environments': [],
            'sandbox': 'read-only', 'approvalPolicy': 'never', 'dynamicTools': [TOOL],
        }))['result']
        exact_id = start['thread']['id']
        (await rpc(server, 3, 'thread/inject_items', {
            'threadId': exact_id,
            'items': [{'type': 'message', 'role': 'user',
                       'content': [{'type': 'input_text', 'text': 'Synthetic history without model turns.'}]}],
        }))['result']
    async with app_server(command, root, environment) as (server, _):
        resumed = (await rpc(server, 2, 'thread/resume', {'threadId': exact_id}))['result']
    return {
        'exact_thread_reopened': resumed['thread']['id'] == exact_id,
        'start_root_count': len(start['runtimeWorkspaceRoots']),
        'resume_root_count': len(resumed['runtimeWorkspaceRoots']),
        'resume_roots_are_single_trial_cwd': resumed['runtimeWorkspaceRoots'] == [str(root)],
        'changed_binding_fields': [name for name in BINDING_FIELDS if start[name] != resumed[name]],
    }


async def run(binary, unshare):
    with TemporaryDirectory(prefix='continuum-binding-offline-') as temporary:
        root = Path(temporary)
        baseline = await check(root / 'default', binary, unshare, False)
        isolated = await check(root / 'no-local', binary, unshare, True)
    return {
        'mode': 'network-isolated-signed-out-injected-history',
        'provider_model_turns': 0,
        'default_environment_profile': baseline,
        'disabled_local_environment_profile': isolated,
    }


async def native_continuity(binary, unshare):
    with TemporaryDirectory(prefix='continuum-native-binding-') as temporary:
        root = Path(temporary)
        workspace, scratch = root / 'checkout', root / 'verification-precheck'
        workspace.mkdir()
        (workspace / '.git').mkdir()
        scratch.mkdir()
        model, effort = 'gpt-5.4-mini', 'medium'
        _, environment, config = launch_config(
            binary, root, root / 'unused-auth', model=model, effort=effort, instructions=INSTRUCTIONS,
            permission_config=permission_config(workspace, binary, scratch))
        profile = test_profile_hashes(config.parent)
        command = [unshare, '-Urn', '--', binary, 'app-server', '--listen', 'stdio://']
        async with app_server(command, workspace, environment) as (server, _):
            effective = (await rpc(server, 2, 'config/read', {'cwd': str(workspace)}))['result']['config']
            verify_permissions(effective, workspace, binary, scratch)
            reply = await rpc(server, 3, 'thread/start', {
                'cwd': str(workspace), 'runtimeWorkspaceRoots': [str(workspace)], 'ephemeral': False,
                'model': model, 'permissions': EDIT, 'allowProviderModelFallback': False,
                'approvalPolicy': 'never', 'developerInstructions': INSTRUCTIONS, 'dynamicTools': [],
            })
            if 'result' not in reply:
                raise RuntimeError(reply.get('error', {}).get('message', 'unsigned thread start rejected'))
            start = reply['result']
            exact_id = start['thread']['id']
            (await rpc(server, 4, 'thread/inject_items', {'threadId': exact_id, 'items': [{
                'type': 'message', 'role': 'user',
                'content': [{'type': 'input_text', 'text': 'Synthetic history without a model request.'}],
            }]}))['result']
        verify_profile_unchanged(config.parent, profile)
        async with app_server(command, workspace, environment) as (server, _):
            cold = (await rpc(server, 2, 'thread/read', {'threadId': exact_id, 'includeTurns': True}))['result']['thread']
            restored = (await rpc(server, 3, 'thread/resume', {'threadId': exact_id}))['result']
            config_after = (await rpc(server, 4, 'config/read', {'cwd': str(workspace)}))['result']['config']
        verify_profile_unchanged(config.parent, profile)
        old, new = settings(start, profile, workspace), settings(restored, profile, workspace)
        return {'mode': 'network-isolated-signed-out-native-profile', 'model_turns': 0, 'quota_rpcs': 0,
                'exact_thread_reopened': cold['id'] == restored['thread']['id'] == exact_id,
                'cold_and_restored_turns_equal': cold['turns'] == restored['thread']['turns'],
                'restored_thread_idle': restored['thread']['status']['type'] == 'idle',
                'effective_config_unchanged': effective == config_after,
                'changed_binding_fields': sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name))}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-continuity', action='store_true')
    args = parser.parse_args()
    codex = shutil.which('codex')
    unshare = shutil.which('unshare')
    if not codex or not unshare or subprocess.check_output([codex, '--version']).strip() != b'codex-cli 0.172.0':
        raise SystemExit('Codex CLI 0.172.0 and Linux unshare are required')
    if args.native_continuity:
        result = asyncio.run(native_continuity(str(Path(codex).resolve()), unshare))
        print(json.dumps({'codex': 'codex-cli 0.172.0', **result}, indent=2))
        passed = (result['exact_thread_reopened'] and result['cold_and_restored_turns_equal']
                  and result['restored_thread_idle'] and result['effective_config_unchanged']
                  and not result['changed_binding_fields'])
        raise SystemExit(0 if passed else 1)
    result = asyncio.run(run(codex, unshare))
    print(json.dumps({'codex': 'codex-cli 0.172.0', **result}, indent=2))
    expected = result['default_environment_profile']['changed_binding_fields'] == ['runtimeWorkspaceRoots']
    corrected = result['disabled_local_environment_profile']['changed_binding_fields'] == []
    recovered = all(case['exact_thread_reopened'] for case in (
        result['default_environment_profile'], result['disabled_local_environment_profile'],
    ))
    raise SystemExit(0 if expected and corrected and recovered else 1)
