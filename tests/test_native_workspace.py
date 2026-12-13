"""Offline native workspace, protocol and operator flows."""

from contextlib import asynccontextmanager, chdir, closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from continuum.__main__ import main
from continuum.store import OfflineTaskStore
from experiments.live import native_workspace as native
from test_experimental_runtime import Scenario


class NativeScenario(Scenario):
    async def submit(self, method, params):
        self.methods.append((method, params))
        if method == 'turn/start':
            await self.event(self.notice('turn/started', turn={'id': 'test-turn'}))
            self.queue_edits(params['input'])
            return 10
        if method == 'turn/interrupt':
            if self.outcome == 'late-edit':
                item = {'id': 'late', 'type': 'fileChange', 'changes': [
                    {'path': 'note.md', 'kind': {'type': 'add'}, 'diff': ''}]}
                self.queued.insert(0, self.notice('item/started', turnId='test-turn', item=item))
            return 11
        raise AssertionError(method)

    def queue_edits(self, user_content):
        repo = self.trial.workspace
        self.assert_source_clean(repo)
        changes = [{'path': str(repo / 'example.py'), 'kind': {'type': 'update', 'move_path': None}, 'diff': ''},
                   {'path': str(repo / 'note.md'), 'kind': {'type': 'add'}, 'diff': ''}]
        item = {'type': 'fileChange', 'id': 'patch-1', 'changes': changes, 'status': 'completed'}
        self.queued.append(self.notice('item/started', turnId='test-turn', item=dict(item, status='inProgress')))
        if self.outcome != 'unsettled-cancel':
            self.queued.append(self.notice('item/completed', turnId='test-turn', item=item))
        status, error = 'completed', None
        if self.outcome in ('cancel', 'late-edit', 'unsettled-cancel'):
            status = 'interrupted'
        if self.outcome == 'limit':
            status, error = 'failed', {'codexErrorInfo': 'usageLimitExceeded', 'message': 'fixture'}
            self.queued.append(self.notice('error', turnId='test-turn', error=error, willRetry=False))
        items = [{'type': 'userMessage', 'id': 'prompt', 'content': user_content}, item]
        self.terminal_turn = {'id': 'test-turn', 'status': status, 'items': items, 'error': error}
        self.queued.append(self.notice('turn/completed', turn=dict(self.terminal_turn, items=[])))

    def assert_source_clean(self, repo):
        if (repo / 'example.py').read_text() != 'VALUE = 1\n':
            raise AssertionError('checkout copied uncommitted data')

    async def read(self, timeout):
        event = self.queued[0]
        await super().read(timeout)
        if event['method'] == 'item/started':
            (self.trial.workspace / 'example.py').write_text('VALUE = 2\n')
            (self.trial.workspace / 'note.md').write_text('Updated behavior.\n')
            if self.outcome == 'out-of-scope':
                (self.trial.workspace / 'hidden.txt').write_text('unexpected')
            if self.outcome in ('cancel', 'late-edit', 'unsettled-cancel'):
                self.request_cancel(self.trial.task.contract.task_id)

    async def ask(self, method, params, seconds=25):
        if method == 'command/exec':
            self.methods.append((method, params))
            if self.outcome == 'test-fails':
                return {'exitCode': 1, 'stderr': 'Ran 2 tests in 0.010s'}
            return {'exitCode': 0, 'stderr': 'Ran 2 tests in 0.010s\n\nOK\n'}
        response = await super().ask(method, params, seconds)
        after = any(name == 'thread/start' for name, _ in self.methods)
        if method == 'config/read':
            response['config'].update(projects={str(self.trial.workspace): {'trust_level': 'trusted'}},
                                      model=self.trial.options['model'], model_reasoning_effort=self.trial.options['effort'])
            if after and self.outcome == 'unapproved-trust':
                response['config']['projects']['/other-workspace'] = {'trust_level': 'trusted'}
            if after and self.outcome == 'model-drift':
                response['config']['model'] = 'different-model'
            if after and self.outcome == 'effort-drift':
                response['config']['model_reasoning_effort'] = 'high'
            if after and self.outcome == 'goals-drift':
                response['config']['features']['goals'] = True
            if after and self.outcome == 'project-setting-drift':
                response['config']['project_doc_max_bytes'] = 5000
            response['config']['default_permissions'] = native.EDIT
            response['config']['sandbox_mode'] = None
            response['config']['permissions'] = {
                name: {'filesystem': paths, 'network': {'enabled': False}}
                for name, paths in native.profile_filesystems(self.trial.workspace, '/usr/bin/python3', self.trial.scratch).items()
            }
            if self.outcome == 'permission-definition-drift' or (after and self.outcome == 'filesystem-drift'):
                response['config']['permissions'][native.CHECK]['filesystem'][':root'] = 'read'
            if after and self.outcome == 'network-drift':
                response['config']['permissions'][native.CHECK]['network']['enabled'] = True
        elif method == 'mcpServerStatus/list' and after and self.outcome == 'mcp-drift':
            response['data'].append({'name': 'unexpected'})
        elif method == 'thread/read' and after and self.outcome == 'hash-drift':
            path = self.trial.root / 'codex-home' / 'config.toml'
            path.write_text(path.read_text() + '\n# unexpected mutation after pinning\n')
        elif method == 'thread/start':
            if self.outcome == 'unapproved-trust-bytes':
                path = self.trial.root / 'codex-home' / 'config.toml'
                with path.open('a') as stream:
                    stream.write('\n[projects."/other-workspace"]\ntrust_level = "trusted"\n')
            response.update(runtimeWorkspaceRoots=[str(self.trial.workspace)],
                            activePermissionProfile={'id': native.EDIT, 'extends': None},
                            sandbox={'type': 'workspaceWrite', 'networkAccess': self.outcome == 'open-network',
                                     'writableRoots': [], 'excludeTmpdirEnvVar': True, 'excludeSlashTmp': True})
        return response


class NativeWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.source = self.root / 'source'
        self.source.mkdir()
        self.auth = self.root / 'fake-auth'
        self.auth.touch()
        (self.source / 'example.py').write_text('VALUE = 1\n')
        (self.source / '.gitignore').write_text('ignored-output.tmp\n')
        tests = self.source / 'tests'
        tests.mkdir()
        (tests / 'test_example.py').write_text('# fixture test\n')
        self.git('init', '-qb', 'main')
        self.git('add', '.')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'base')
        (self.source / 'example.py').write_text('VALUE = 999\n')
        self.enterContext(chdir(self.source))
        self.enterContext(patch.dict(os.environ, {'XDG_STATE_HOME': str(self.root / 'state')}))
        self.enterContext(patch.object(native, 'settings_from_config', return_value=('fixture-model', None)))
        self.command = ['run-native', 'Improve the example.', '--change', 'example.py', '--change', 'note.md',
                        '--require-text', 'example.py=VALUE = 2', '--require-text', 'note.md=Updated',
                        '--test', 'test_example.py', '--min-tests', '2']
        self.db = self.root / 'state' / 'continuum' / 'tasks.db'

    def git(self, *args):
        subprocess.run(['git', '-C', str(self.source), *args], check=True, capture_output=True)

    @staticmethod
    def cli(args):
        stdout = StringIO()
        with redirect_stdout(stdout), redirect_stderr(StringIO()):
            result = main(args)
        return result, json.loads(stdout.getvalue()) if stdout.getvalue() else None

    def run_case(self, outcome):
        def cancel(task_id):
            result, state = self.cli(['cancel', '--task', task_id, '--confirm'])
            self.assertEqual((result, state['state']), (0, 'draining'))

        @asynccontextmanager
        async def transport(_command, _environment, run, **_kwargs):
            self.server = NativeScenario(run, outcome, cancel)
            try:
                yield self.server
            finally:
                self.server.running = False
                run.report['server_process_group_empty'] = True

        code, preview = self.cli(self.command + ['--preview'])
        self.assertEqual((code, preview['state']), (0, 'preview'))
        with (patch.object(native, 'native_environment', return_value=('/usr/bin/python3', self.auth)),
              patch.object(native, 'running_server', new=transport)):
            return self.cli(self.command + ['--approve', preview['approval']])

    def test_preview_needs_no_state_or_auth_and_approval_is_exact(self):
        with patch.object(native, 'native_environment') as environment:
            self.assertEqual(self.cli(['status']), (0, {'mode': 'codex-local', 'tasks': []}))
            status, preview = self.cli(self.command + ['--preview'])
            self.assertEqual(status, 0)
            self.assertEqual(preview['max_turns'], 1)
            self.assertFalse(preview['permissions']['network'])
            self.assertFalse(self.db.exists())
            self.assertEqual(self.cli(self.command + ['--approve', 'wrong']), (1, None))
            environment.assert_not_called()

    def test_exact_multi_file_native_completion_and_readonly_test(self):
        status, result = self.run_case('completed')
        self.assertEqual((status, result['state']), (0, 'completed'))
        self.assertFalse(self.server.running)
        request, = [params['input'][0]['text'] for name, params in self.server.methods if name == 'turn/start']
        self.assertTrue(request.startswith('Improve the example.\n'))
        self.assertIn('VALUE = 1', request)
        self.assertNotIn('VALUE = 999', request)
        self.assertIn('"note.md": null', request)
        calls = [params for name, params in self.server.methods if name == 'command/exec']
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]['permissionProfile'], native.CHECK)
        self.assertEqual(calls[0]['env']['TMPDIR'], str(self.server.trial.scratch))
        self.assertFalse(self.server.trial.scratch.exists())
        self.assertEqual(calls[0]['command'], ['/usr/bin/python3', '-B', '-m', 'unittest', 'discover',
                                               '-s', 'tests', '-p', 'test_example.py'])
        self.assertEqual((self.source / 'example.py').read_text(), 'VALUE = 999\n')
        self.assertFalse((self.source / 'note.md').exists())
        code, listed = self.cli(['status', '--task', result['task']])
        self.assertEqual((code, listed['state']), (0, 'completed'))

    def test_active_cancel_interrupts_exact_turn_and_preserves_verified_changes(self):
        status, result = self.run_case('cancel')
        self.assertEqual((status, result['state'], result['checkpoint_present']), (0, 'canceled', True))
        self.assertFalse(self.server.running)
        self.assertEqual([params for name, params in self.server.methods if name == 'turn/interrupt'],
                         [{'threadId': 'test-thread', 'turnId': 'test-turn'}])
        self.assertNotIn('command/exec', [name for name, _ in self.server.methods])
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            capture = store.capture_evidence(result['task'], 1)
            self.assertEqual([entry.path for entry in capture.manifest.artifacts], ['example.py', 'note.md'])
            self.assertIsNone(store.pending_wake(result['task'], 1))
        self.assertEqual(self.cli(['cancel', '--task', result['task'], '--confirm']), (1, None))
        status, data = self.cli(['status', '--task', result['task'], '--recovery'])
        self.assertEqual((status, data['checkpoint_verified']), (0, True))
        (self.server.trial.workspace / 'ignored-output.tmp').write_text('unverified local change')
        self.assertEqual(self.cli(['status', '--task', result['task'], '--recovery']), (1, None))

    def test_unresolved_edit_blocks_cancellation_even_with_terminal_notification(self):
        _, result = self.run_case('unsettled-cancel')
        self.assertEqual((result['state'], result['failure']), ('blocked', 'native-edit-history-unsettled'))

    def test_new_edit_after_cancel_blocks(self):
        _, result = self.run_case('late-edit')
        self.assertEqual((result['state'], result['failure']), ('blocked', 'native-edit-after-cancel'))

    def test_unlisted_change_blocks_before_validation_command(self):
        _, result = self.run_case('out-of-scope')
        self.assertEqual(result['state'], 'blocked')
        self.assertNotIn('command/exec', [name for name, _ in self.server.methods])

    def test_native_test_failure_blocks_completion(self):
        _, result = self.run_case('test-fails')
        self.assertEqual((result['state'], result['failure']), ('blocked', 'approved-native-test-failed'))

    def test_native_terminal_limit_parks_without_test_or_wake(self):
        status, result = self.run_case('limit')
        self.assertEqual((status, result['state'], result['checkpoint_present']), (0, 'waiting', True))
        self.assertNotIn('command/exec', [name for name, _ in self.server.methods])
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            self.assertIsNone(store.pending_wake(result['task'], 1))

    def test_permission_drift_rejects_before_any_model_turn(self):
        status, result = self.run_case('open-network')
        self.assertEqual((status, result['state']), (1, 'rejected'))
        self.assertNotIn('turn/start', [name for name, _ in self.server.methods])

    def test_actual_readonly_profile_drift_refuses_before_thread_creation(self):
        status, result = self.run_case('permission-definition-drift')
        self.assertEqual((status, result['state'], result['failure']),
                         (1, 'rejected', 'native-permission-definition-mismatch'))
        self.assertNotIn('thread/start', [name for name, _ in self.server.methods])

    def test_config_verified_before_and_after_thread_start(self):
        status, result = self.run_case('completed')
        self.assertEqual((status, result['state']), (0, 'completed'))
        names = [method for method, _ in self.server.methods]
        self.assertEqual(names[:6], ['config/read', 'mcpServerStatus/list', 'thread/start',
                                    'config/read', 'mcpServerStatus/list', 'turn/start'])
        import tomllib
        config = tomllib.loads((self.server.trial.root / 'codex-home' / 'config.toml').read_text())
        self.assertEqual(config['projects'], {str(self.server.trial.workspace): {'trust_level': 'trusted'}})

    def test_post_thread_drift_blocks_before_model_turn(self):
        expected = {
            'unapproved-trust': 'native-effective-project-trust-mismatch',
            'unapproved-trust-bytes': 'profile-file-changed:config.toml',
            'model-drift': 'native-effective-model-or-effort-mismatch',
            'effort-drift': 'native-effective-model-or-effort-mismatch',
            'filesystem-drift': 'native-permission-definition-mismatch',
            'network-drift': 'native-permission-definition-mismatch',
            'goals-drift': 'effective-test-config-mismatch',
            'mcp-drift': 'unexpected-mcp-inventory',
            'project-setting-drift': 'native-effective-config-changed-after-thread-start',
        }
        for outcome, reason in expected.items():
            with self.subTest(outcome=outcome), patch.dict(os.environ, {'XDG_STATE_HOME': str(self.root / outcome)}):
                status, result = self.run_case(outcome)
                self.assertEqual((status, result['state'], result['failure']), (1, 'rejected', reason))
                self.assertNotIn('turn/start', [method for method, _ in self.server.methods])

    def test_configuration_changed_after_pinning_blocks_before_test(self):
        status, result = self.run_case('hash-drift')
        self.assertEqual((status, result['state'], result['failure']),
                         (1, 'blocked', 'profile-file-changed:config.toml'))
        self.assertNotIn('command/exec', [method for method, _ in self.server.methods])
