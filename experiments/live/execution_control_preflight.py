"""Check Codex schemas, unsigned startup and optional no-network empty-thread metadata."""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic


def schema(path):
    return json.loads(path.read_text())


def methods(path):
    return {
        variant['properties']['method']['enum'][0]
        for variant in schema(path)['oneOf']
    }


async def rpc(server, request_id, method, params):
    async def receive():
        while True:
            response = json.loads(await server.stdout.readline())
            if 'method' in response and 'id' not in response:
                continue
            if response.get('id') != request_id or 'method' in response:
                raise RuntimeError('Unexpected App Server message')
            return response

    request = {'id': request_id, 'method': method, 'params': params}
    server.stdin.write(json.dumps(request).encode() + b'\n')
    await server.stdin.drain()
    return await asyncio.wait_for(receive(), timeout=10)


@asynccontextmanager
async def app_server(command, directory, environment):
    started = monotonic()
    server = await asyncio.create_subprocess_exec(
        *command, cwd=directory, env=environment, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        response = await rpc(server, 1, 'initialize', {
            'clientInfo': {'name': 'continuum_execution_preflight', 'version': '0.0.0'},
            'capabilities': {'experimentalApi': True},
        })
        if not isinstance(response.get('result'), dict):
            raise RuntimeError('App Server did not acknowledge initialization')
        elapsed = monotonic() - started
        server.stdin.write(b'{"method":"initialized"}\n')
        await server.stdin.drain()
        yield server, elapsed
        server.stdin.close()
        await asyncio.wait_for(server.wait(), timeout=10)
        if server.returncode != 0:
            raise RuntimeError('App Server did not exit cleanly on stdin close')
    finally:
        if server.returncode is None:
            server.kill()
            await server.wait()


async def smoke(binary, directory, environment, metadata_only):
    command = [binary, 'app-server', '--listen', 'stdio://']
    if metadata_only:
        # No network access or credentials even if a provider tries to prewarm.
        unshare = shutil.which('unshare')
        if unshare is None:
            raise RuntimeError('unshare is required for the no-network metadata trial')
        command = [unshare, '-Urn', '--', *command, '--disable', 'goals']

    async with app_server(command, directory, environment) as (server, elapsed):
        if not metadata_only:
            return elapsed, None
        response = await rpc(server, 2, 'thread/start', {
            'cwd': str(directory), 'ephemeral': False, 'sandbox': 'read-only',
            'approvalPolicy': 'never',
        })
        thread = response.get('result', {}).get('thread', {})
        if not thread.get('id') or thread.get('ephemeral') is not False:
            raise RuntimeError('Could not create a persistent-mode empty test thread')
        thread_id = thread['id']
        read = await rpc(server, 3, 'thread/read', {'threadId': thread_id})
        read_id = read.get('result', {}).get('thread', {}).get('id')

    async with app_server(command, directory, environment) as (server, _):
        resume = await rpc(server, 2, 'thread/resume', {'threadId': thread_id, 'excludeTurns': True})
        resumed_id = resume.get('result', {}).get('thread', {}).get('id')
        error = resume.get('error', {})
        message = error.get('message', '')
        # Preserve a coarse classification and never publish paths or native IDs.
        if resumed_id == thread_id:
            status = 'exact-id-matches'
        elif 'not found' in message.lower() or 'no rollout found' in message.lower():
            status = 'empty-thread-not-recoverable'
        else:
            status = 'error' if error else 'identity-mismatch'

    return elapsed, {'network_namespace': 'isolated', 'empty_thread_started': True,
                     'same_process_read_matches': read_id == thread_id,
                     'empty_thread_resume_after_restart': status,
                     'resume_error_code': error.get('code')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--empty-thread-metadata', action='store_true')
    args = parser.parse_args()
    binary = shutil.which('codex')
    if binary is None:
        raise RuntimeError('Codex is required for this preflight')
    with TemporaryDirectory(prefix='continuum-execution-preflight-') as temporary:
        root = Path(temporary)
        environment = {'HOME': str(root), 'CODEX_HOME': str(root / 'codex-home'),
                       'PATH': os.defpath, 'LANG': 'C'}
        (root / 'codex-home').mkdir()
        version = subprocess.check_output(
            [binary, '--version'], text=True, cwd=root, env=environment, timeout=10,
        ).strip()
        stable, experimental = root / 'stable', root / 'experimental'
        for target, extra in ((stable, []), (experimental, ['--experimental'])):
            subprocess.run(
                [binary, 'app-server', 'generate-json-schema', '--out', str(target), *extra],
                check=True, cwd=root, env=environment, timeout=10,
            )

        requests = {'thread/start', 'thread/read', 'thread/resume', 'thread/goal/get',
                    'turn/start', 'turn/interrupt', 'account/rateLimits/read'}
        events = {'turn/started', 'turn/completed', 'item/started', 'item/completed',
                  'thread/status/changed', 'thread/tokenUsage/updated', 'account/rateLimits/updated'}
        observed_requests = methods(stable / 'ClientRequest.json')
        observed_events = methods(stable / 'ServerNotification.json')
        interrupt_fields = schema(stable / 'v2/TurnInterruptParams.json')['required']
        resume_fields = schema(stable / 'v2/ThreadResumeParams.json')['required']
        dynamic_tools = (
            'dynamicTools' in schema(experimental / 'v2/ThreadStartParams.json')['properties']
            and 'dynamicTools' not in schema(stable / 'v2/ThreadStartParams.json')['properties']
            and 'item/tool/call' in methods(experimental / 'ServerRequest.json')
        )
        if (not requests <= observed_requests or not events <= observed_events
                or set(interrupt_fields) != {'threadId', 'turnId'}
                or resume_fields != ['threadId'] or not dynamic_tools):
            raise RuntimeError('Installed App Server schema differs from the trial protocol')

        elapsed, metadata = asyncio.run(smoke(binary, root, environment, args.empty_thread_metadata))
    print(json.dumps({
        'codex': version,
        'stable_requests': sorted(requests),
        'stable_notifications': sorted(events),
        'required_interrupt_fields': sorted(interrupt_fields),
        'required_resume_fields': resume_fields,
        'dynamic_tools_experimental': dynamic_tools,
        'isolated_unsigned_initialize_and_shutdown': 'passed',
        'unsigned_spawn_to_initialize_seconds': elapsed,
        'empty_thread_metadata_trial': metadata,
        'thread_metadata_requests': 3 if metadata is not None else 0,
        'model_turn_requests': 0,
        'authenticated_quota_reads': 0,
    }, indent=2))


if __name__ == '__main__':
    main()
