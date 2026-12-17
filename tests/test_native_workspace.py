"""Offline native workspace, protocol and operator flows."""

from contextlib import asynccontextmanager, chdir, closing, redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import asdict
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import unittest
from unittest.mock import patch

from continuum.__main__ import main
from continuum.capture import capture_workspace
from continuum.lifecycle import ContractError
from continuum.store import OfflineTaskStore
from experiments.live import native_workspace as native
from experiments.live.experimental_runtime import owner, request_record
from test_experimental_runtime import Scenario


class NativeScenario(Scenario):
    def __init__(self, run, outcome, request_cancel):
        super().__init__(run, outcome, request_cancel)
        self.turns = []
        self.ack = None

    async def submit(self, method, params):
        self.methods.append((method, params))
        if method == 'turn/start':
            self.ack = 'test-turn' if not self.turns else 'test-turn-2'
            await self.event(self.notice('turn/started', turn={'id': self.ack}))
            self.queue_edits(params['input'])
            return 10
        if method == 'turn/interrupt':
            if self.outcome == 'late-edit':
                item = {'id': 'late', 'type': 'fileChange', 'changes': [
                    {'path': 'note.md', 'kind': {'type': 'add'}, 'diff': ''}]}
                self.queued.insert(0, self.notice('item/started', turnId='test-turn', item=item))
            return 11
        if method == 'command/exec':
            return 20
        raise AssertionError(method)

    async def result(self, request_id, seconds=25):
        if request_id == 10:
            if self.outcome == 'reply-lost' and self.ack == 'test-turn-2':
                raise native.TrialError('rpc-or-event-timeout')
            return {'turn': {'id': self.ack, 'status': 'inProgress'}}
        if request_id == 20:
            if self.outcome == 'verifier-changed-during-check':
                (self.trial.workspace / 'tests' / 'support.py').write_text('# unexpected replacement\n')
            if self.outcome == 'test-fails':
                return {'exitCode': 1, 'stderr': 'Ran 2 tests in 0.010s'}
            if self.outcome == 'assertion-failure-first' and len(self.turns) == 1:
                stderr = ('FAIL: test_expected (test_example.Example.test_expected)\n'
                          'Traceback (most recent call last):\n'
                          f'  File "{self.trial.workspace}/example.py", line 2, in check\n'
                          '    do_not_share_source_text\n'
                          '  File "/outside/secret.py", line 8, in private\n'
                          'AssertionError: private failure message\n\n'
                          'Ran 2 tests in 0.010s\n\nFAILED (failures=1)\n')
                return {'exitCode': 1, 'stderr': stderr, 'stdout': 'private stdout'}
            if self.outcome == 'test-timeout':
                return {'exitCode': 124, 'stderr': 'Ran 2 tests in 0.010s\n\nOK\n'}
            return {'exitCode': 0, 'stderr': 'Ran 2 tests in 0.010s\n\nOK\n'}
        return await super().result(request_id, seconds)

    def queue_edits(self, user_content):
        repo = self.trial.workspace
        if not self.turns:
            self.assert_source_clean(repo)
        changes = [{'path': str(repo / 'example.py'), 'kind': {'type': 'update', 'move_path': None}, 'diff': ''},
                   {'path': str(repo / 'note.md'), 'kind': {'type': 'add'}, 'diff': ''}]
        if self.outcome in ('partial', 'partial-limit', 'unfinished', 'cancel-between', 'history-drift',
                            'deadline-between', 'config-between', 'unreceipted-between', 'reply-lost'):
            changes = changes[1:] if self.turns else changes[:1]
        if self.outcome == 'unfinished' and self.turns:
            changes = changes[:0]
        item = {'type': 'fileChange', 'id': 'patch-' + self.ack, 'changes': changes, 'status': 'completed'}
        if changes:
            self.queued.append(self.notice('item/started', turnId=self.ack, item=dict(item, status='inProgress')))
        if changes and self.outcome != 'unsettled-cancel':
            self.queued.append(self.notice('item/completed', turnId=self.ack, item=item))
        status, error = 'completed', None
        if self.outcome in ('cancel', 'late-edit', 'unsettled-cancel'):
            status = 'interrupted'
        if self.outcome == 'limit' or (self.outcome == 'partial-limit' and self.turns):
            status, error = 'failed', {'codexErrorInfo': 'usageLimitExceeded', 'message': 'fixture'}
            self.queued.append(self.notice('error', turnId=self.ack, error=error, willRetry=False))
        items = [{'type': 'userMessage', 'id': 'prompt', 'content': user_content}]
        if changes:
            items.append(item)
        self.terminal_turn = {'id': self.ack, 'status': status, 'items': items, 'error': error}
        self.turns.append(self.terminal_turn)
        self.queued.append(self.notice('turn/completed', turn=dict(self.terminal_turn, items=[])))

    def assert_source_clean(self, repo):
        if (repo / 'example.py').read_text() != 'VALUE = 1\n':
            raise AssertionError('checkout copied uncommitted data')

    async def read(self, timeout):
        event = self.queued[0]
        await super().read(timeout)
        if event['method'] == 'item/started':
            files = {'example.py': 'VALUE = 2\n', 'note.md': 'Updated behavior.\n'}
            for change in event['params']['item']['changes']:
                path = Path(change['path'])
                path.write_text(files[path.name])
            if self.outcome == 'out-of-scope':
                (self.trial.workspace / 'hidden.txt').write_text('unexpected')
            if self.outcome == 'verifier-changed-during-turn':
                (self.trial.workspace / 'tests' / 'support.py').unlink()
            if self.outcome in ('cancel', 'late-edit', 'unsettled-cancel'):
                self.request_cancel(self.trial.task.contract.task_id)

    async def ask(self, method, params, seconds=25):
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
                for name, paths in native.profile_filesystems(
                    self.trial.workspace, '/usr/bin/python3', self.trial.scratch,
                    self.trial.options.get('directories', ()), self.trial.read_only_paths()).items()
            }
            if self.outcome == 'permission-definition-drift' or (after and self.outcome == 'filesystem-drift'):
                response['config']['permissions'][native.CHECK]['filesystem'][':root'] = 'read'
            if after and self.outcome == 'network-drift':
                response['config']['permissions'][native.CHECK]['network']['enabled'] = True
            if after and self.turns and self.outcome == 'config-between':
                response['config']['permissions'][native.CHECK]['network']['enabled'] = True
        elif method == 'mcpServerStatus/list' and after and self.outcome == 'mcp-drift':
            response['data'].append({'name': 'unexpected'})
        elif method == 'thread/read':
            response['thread']['turns'] = deepcopy(self.turns)
            if after and self.outcome == 'hash-drift':
                path = self.trial.root / 'codex-home' / 'config.toml'
                path.write_text(path.read_text() + '\n# unexpected mutation after pinning\n')
            if self.trial.verified_turns and len(self.turns) == 1:
                if self.outcome == 'cancel-between':
                    self.request_cancel(self.trial.task.contract.task_id)
                elif self.outcome == 'history-drift':
                    response['thread']['turns'][0]['items'][0]['content'][0]['text'] = 'different original request'
                elif self.outcome == 'deadline-between':
                    self.trial.deadline = 0
                elif self.outcome == 'unreceipted-between':
                    (self.trial.workspace / 'note.md').write_text('Unreceipted change.\n')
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
        (tests / 'support.py').write_text('# fixture verifier dependency\n')
        (self.source / 'verifier_helper.py').write_text('EXPECTED = 2\n')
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

    def run_case(self, outcome, *, max_turns=1):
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

        command = self.command if max_turns == 1 else self.command + ['--max-turns', str(max_turns)]
        code, preview = self.cli(command + ['--preview'])
        self.assertEqual((code, preview['state']), (0, 'preview'))
        with (patch.object(native, 'native_environment', return_value=('/usr/bin/python3', self.auth)),
              patch.object(native, 'running_server', new=transport)):
            return self.cli(command + ['--approve', preview['approval']])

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
        self.assertEqual(calls[0]['command'], native.verification_command('test_example.py'))
        self.assertEqual(calls[0]['command'][:5], ['/usr/bin/python3', '-I', '-S', '-B', '-c'])
        self.assertEqual((self.source / 'example.py').read_text(), 'VALUE = 999\n')
        self.assertFalse((self.source / 'note.md').exists())
        code, listed = self.cli(['status', '--task', result['task']])
        self.assertEqual((code, listed['state']), (0, 'completed'))
        self.assertEqual(Path(listed['workspace']), self.server.trial.workspace)
        self.assertNotIn('thread_id', listed)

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

    def test_pilot_approval_binds_budget_and_keeps_selected_verifier_outside_edits(self):
        code, preview = self.cli(self.command + ['--max-turns', '2', '--seconds', '300', '--preview'])
        self.assertEqual((code, preview['max_turns'], preview['budget_seconds']), (0, 2, 300))
        self.assertEqual(self.cli(self.command + ['--approve', preview['approval']]), (1, None))
        self.assertEqual(self.cli(self.command + ['--seconds', '300', '--preview']), (1, None))
        self.assertEqual(self.cli(self.command + ['--change', 'tests/test_example.py', '--require-text',
                                                 'tests/test_example.py=fixture', '--max-turns', '2',
                                                 '--preview']), (1, None))

    def test_approval_protects_verifier_tree_and_support_for_each_turn_budget(self):
        with patch.object(native, 'native_environment') as auth:
            for turns in ('1', '2'):
                command = self.command + ['--max-turns', turns, '--verification-support', 'verifier_helper.py']
                with self.subTest(turns=turns):
                    code, preview = self.cli(command + ['--preview'])
                    self.assertEqual((code, preview['verification']['support']), (0, ['verifier_helper.py']))
                    self.assertEqual(self.cli(self.command + ['--max-turns', turns, '--approve',
                                                           preview['approval']]), (1, None))
                    for path in ('tests/test_example.py', 'tests/support.py', 'tests/test_new.py', 'verifier_helper.py'):
                        overlapping = command + ['--change', path, '--require-text', path + '=text', '--preview']
                        self.assertEqual(self.cli(overlapping), (1, None))
                    development = command + ['--change', 'dev_tests/test_new.py', '--require-text',
                                             'dev_tests/test_new.py=test_feature', '--preview']
                    self.assertEqual(self.cli(development)[0], 0)
                    missing = [arg if arg != 'test_example.py' else 'test_uncommitted.py' for arg in command]
                    self.assertEqual(self.cli(missing + ['--preview']), (1, None))
            auth.assert_not_called()

    def test_profile_refusal_explains_the_reason_without_echoing_input(self):
        path = self.source / 'continuum.toml'
        path.write_text('[native\nprivate_task_data')
        output = StringIO()
        with (redirect_stderr(output), patch.object(native, 'native_environment') as auth):
            code = main(self.command + ['--profile', str(path), '--preview'])
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue().strip(), 'Continuum: invalid-project-profile-toml')
        auth.assert_not_called()

    def test_project_profile_resolves_task_scope_without_granting_observation(self):
        profile = self.source / 'continuum.toml'
        profile.write_text('[native]\nworkspace = "."\nchanges = ["example.py", "note.md"]\n'
                           'test = "test_example.py"\nverification_support = ["verifier_helper.py"]\n'
                           'min_tests = 2\nseconds = 150\nmax_turns = 2\ntask_ttl_seconds = 1200\n')
        command = ['run-native', 'Improve the checked behavior.', '--profile', str(profile),
                   '--require-text', 'example.py=VALUE = 2']
        with patch.object(native, 'native_environment') as environment:
            code, preview = self.cli(command + ['--seconds', '120', '--preview'])
            self.assertEqual((code, preview['paths'], preview['test'], preview['budget_seconds']),
                             (0, ['example.py'], 'test_example.py', 120))
            self.assertEqual(preview['verification']['support'], ['verifier_helper.py'])
            self.assertNotIn('continuity', preview)
            for flags in (['--seconds', '151'], ['--min-tests', '1'], ['--change', 'out.py'],
                          ['--test', 'test_other.py'], ['--allow-quota-read']):
                self.assertEqual(self.cli(command + flags + ['--preview']), (1, None))
            self.assertEqual(self.cli(command + ['--experimental-continuity', '--preview'])[1]
                             ['continuity']['task_ttl_seconds'], 1200)
            code, observation = self.cli(command + ['--observe-on-limit', '--preview'])
            self.assertEqual((code, observation['continuity']),
                             (0, {'mode': 'experimental-observation', 'task_ttl_seconds': 1200,
                                  'hint_reads': 1, 'quota_reads': 1, 'canary_turns': 0}))
            profile.write_text(profile.read_text() + '# changed after preview\n')
            self.assertEqual(self.cli(command + ['--seconds', '120', '--approve', preview['approval']]), (1, None))
            profile.write_text(profile.read_text() + 'allow_canary = true\n')
            self.assertEqual(self.cli(command + ['--preview']), (1, None))
            environment.assert_not_called()

    def test_verification_contract_fences_approved_command_and_worktree_bytes(self):
        self.git('restore', '--', 'example.py')
        code, plan = self.cli(self.command + ['--verification-support', 'verifier_helper.py', '--preview'])
        self.assertEqual(code, 0)
        deadline = monotonic() + 20
        native.verify_verification(self.source, plan, deadline=deadline)
        with self.assertRaisesRegex(native.TrialError, 'verification-contract-unverified'):
            native.verify_verification(self.source, plan | {'verification': None}, deadline=deadline)
        altered = plan['verification'] | {'command': ['/usr/bin/python3', '--version']}
        with self.assertRaisesRegex(native.TrialError, 'verification-contract-unverified'):
            native.verify_verification(self.source, plan | {'verification': altered}, deadline=deadline)
        altered = plan['verification'] | {'executable': 'invalid'}
        with self.assertRaisesRegex(native.TrialError, 'verification-contract-unverified'):
            native.verify_verification(self.source, plan | {'verification': altered}, deadline=deadline)
        support = self.source / 'verifier_helper.py'
        support.write_text('EXPECTED = 1\n')
        with self.assertRaisesRegex(native.TrialError, 'verification-files-changed'):
            native.verify_verification(self.source, plan, deadline=deadline)
        self.git('restore', '--', 'verifier_helper.py')
        (self.source / 'tests' / 'added.py').touch()
        with self.assertRaisesRegex(native.TrialError, 'verification-files-changed'):
            native.verify_verification(self.source, plan, deadline=deadline)

    def test_verifier_change_after_checkout_blocks_before_server_start(self):
        code, preview = self.cli(self.command + ['--preview'])
        self.assertEqual(code, 0)
        execute = native.execute_with_scratch

        async def modified(run, task_id, binary, auth):
            (run.workspace / 'tests' / 'test_example.py').write_text('# unexpected replacement\n')
            return await execute(run, task_id, binary, auth)

        with (patch.object(native, 'execute_with_scratch', new=modified),
              patch.object(native, 'native_environment', return_value=('/usr/bin/python3', self.auth)),
              patch.object(native, 'running_server') as transport):
            result, task = self.cli(self.command + ['--approve', preview['approval']])
        self.assertEqual((result, task['state'], task['failure']),
                         (1, 'rejected', 'native-verification-files-changed'))
        transport.assert_not_called()

    def test_fixed_runner_imports_candidate_without_loading_project_unittest(self):
        check = self.source / 'tests' / 'test_example.py'
        check.write_text('import unittest, example, verifier_helper\n'
                         'class Approved(unittest.TestCase):\n'
                         '    def test_result(self):\n'
                         '        self.assertEqual(example.VALUE, verifier_helper.EXPECTED)\n')
        (self.source / 'unittest.py').write_text('raise RuntimeError("unexpected project module")\n')
        (self.source / 'example.py').write_text('VALUE = 2\n')
        finished = subprocess.run(native.verification_command('test_example.py'), cwd=self.source,
                                  capture_output=True, text=True, timeout=10)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn('Ran 1 test', finished.stderr)

    def test_verifier_drift_blocks_before_or_after_readonly_check(self):
        for outcome, expected_checks, turns in (('verifier-changed-during-turn', 0, 1),
                                                  ('verifier-changed-during-check', 1, 2)):
            with self.subTest(outcome=outcome), patch.dict(os.environ, {'XDG_STATE_HOME': str(self.root / outcome)}):
                code, task = self.run_case(outcome, max_turns=turns)
                self.assertEqual((code, task['state'], task['failure']),
                                 (1, 'blocked', 'native-verification-files-changed'))
                methods = [method for method, _ in self.server.methods]
                self.assertEqual(methods.count('turn/start'), 1)
                self.assertEqual(methods.count('command/exec'), expected_checks)

    def test_pilot_stops_after_first_independently_verified_completion(self):
        code, result = self.run_case('completed', max_turns=2)
        self.assertEqual((code, result['state'], result['attempt'], result['max_attempts']), (0, 'completed', 1, 2))
        self.assertEqual([name for name, _ in self.server.methods].count('turn/start'), 1)
        self.assertEqual(result['execution']['verified_turns'], [{'outcome': 'completed', 'unmet': None}])

    def test_pilot_reuses_request_binding_and_thread_for_missing_work(self):
        code, result = self.run_case('partial', max_turns=2)
        self.assertEqual((code, result['state'], result['attempt']), (0, 'completed', 2))
        methods = [name for name, _ in self.server.methods]
        self.assertEqual((methods.count('thread/start'), methods.count('turn/start'), methods.count('command/exec')),
                         (1, 2, 1))
        submitted = [params for name, params in self.server.methods if name == 'turn/start']
        self.assertEqual([row['threadId'] for row in submitted], ['test-thread'] * 2)
        self.assertTrue(all('effort' not in params for params in submitted))
        self.assertIn('Improve the example.\n', submitted[1]['input'][0]['text'])
        self.assertIn('native-completion-paths-missing', submitted[1]['input'][0]['text'])
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            task = store.get(result['task'], 1)
            record = request_record(store, task)
            self.assertEqual((record['request'], record['model'], record['effort'], record['max_turns']),
                             ('Improve the example.', 'fixture-model', None, 2))
            self.assertEqual(task.contract.criteria, native.NativeRun.criteria)
            events = [json.loads(row['payload'])['event'] for row in store.history(*native.key(task))[1:]]
            self.assertEqual([row['action'] for row in events],
                             ['start', 'turn_ended', 'pilot_turn', 'turn_ended', 'complete'])
            self.assertEqual([row['binding_id'] for row in events], [task.binding.binding_id] * len(events))
            self.assertEqual(events[1]['evidence_ref'], 'native-turn:test-turn')
            self.assertEqual(events[3]['evidence_ref'], 'native-turn:test-turn-2')
            self.assertIsNone(store.pending_wake(*native.key(task)))

    def test_pilot_rechecks_only_a_verified_unittest_assertion_failure(self):
        code, result = self.run_case('assertion-failure-first', max_turns=2)
        self.assertEqual((code, result['state'], result['attempt']), (0, 'completed', 2))
        self.assertEqual([name for name, _ in self.server.methods].count('command/exec'), 2)
        self.assertEqual(result['execution']['verified_turns'][0]['unmet'], 'approved-native-test-assertions-failed')
        prompt = [p['input'][0]['text'] for method, p in self.server.methods if method == 'turn/start'][-1]
        for value in ('test_example.Example.test_expected', 'AssertionError', 'example.py', 'named-local-tests'):
            self.assertIn(value, prompt)
        for value in ('private failure message', '/outside', 'private stdout', 'do_not_share_source_text', str(self.root)):
            self.assertNotIn(value, prompt)

    def directory_repository(self):
        for path in ('package', 'package/nested', 'package-extra'):
            (self.source / path).mkdir()
        for path in ('package/main.py', 'package/nested/helper.py', 'package-extra/main.py'):
            (self.source / path).write_text('VALUE = 1\n')
            self.git('add', path)
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'package')
        self.git('restore', '--', 'example.py')
        return ['run-native', 'Update package.', '--experimental-change-dir', 'package',
                '--context', 'example.py', '--require-text', 'package/main.py=VALUE = 2', '--test', 'test_example.py']

    def test_directory_scope_previews_committed_context_without_live_admission(self):
        command = self.directory_repository()
        code, preview = self.cli(command + ['--preview'])
        self.assertEqual((code, preview['directories'], preview['read_only_context']),
                         (0, ['package'], ['example.py']))
        self.assertIn('example.py', preview['source_file_digests'])
        with patch.object(native, 'native_environment') as auth:
            self.assertEqual(self.cli(command + ['--approve', preview['approval']]), (1, None))
            auth.assert_not_called()
        self.assertEqual(self.cli(command + ['--experimental-change-dir', 'package/nested', '--preview']), (1, None))
        self.assertEqual(self.cli(command + ['--experimental-change-dir', 'tests', '--preview']), (1, None))
        self.assertEqual(self.cli(command + ['--verification-support', 'package/nested/helper.py',
                                              '--preview']), (1, None))
        self.assertEqual(self.cli(command + ['--require-text', 'package-extra/main.py=2', '--preview']), (1, None))

    def test_directory_scope_fences_native_receipts_changes_and_sandbox(self):
        self.directory_repository()
        baseline = capture_workspace(self.source, (), explicitly_authorized=True)
        _, spec = self.cli(['run-native', 'Update package.', '--change', 'package/main.py',
                            '--require-text', 'package/main.py=2', '--test', 'test_example.py', '--preview'])
        options = spec | {'workspace': str(self.source), 'directories': ('package',), 'baseline': asdict(baseline)}
        run = native.NativeRun(None, options, self.root)
        inner = self.source / 'package/nested/helper.py'
        inner.write_text('VALUE = 2\n')
        profiles = native.profile_filesystems(self.source, '/usr/bin/python3', self.root / 'scratch', ('package',))
        self.assertEqual(profiles[native.EDIT][str(self.source)], 'read')
        self.assertEqual(profiles[native.EDIT][str(self.source / 'package')], 'write')
        with self.assertRaisesRegex(native.TrialError, 'without-native-receipt'):
            run.snapshot()
        change = {'path': str(inner), 'kind': {'type': 'update', 'move_path': None}, 'diff': ''}
        run.effects['fixture'] = {'changes': [change]}
        manifest = run.snapshot()
        self.assertEqual([row.path for row in manifest.artifacts], ['package/nested/helper.py'])
        bad = {'id': 'foreign', 'changes': [{**change, 'path': 'package-extra/main.py'}]}
        with self.assertRaisesRegex(native.TrialError, 'out-of-scope'):
            run.observe_effect('item/started', bad)
        (self.source / 'package-extra/main.py').write_text('VALUE = 3\n')
        with self.assertRaises(ContractError):
            run.snapshot(manifest)

    def test_pilot_second_turn_limit_preserves_both_turns_work_without_a_wake(self):
        code, result = self.run_case('partial-limit', max_turns=2)
        self.assertEqual((code, result['state'], result['attempt']), (0, 'waiting', 2))
        self.assertNotIn('command/exec', [name for name, _ in self.server.methods])
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            capture = store.capture_evidence(result['task'], 1)
            self.assertEqual([a.path for a in capture.manifest.artifacts], ['example.py', 'note.md'])
            self.assertIsNone(store.pending_wake(result['task'], 1))

    def test_pilot_cancellation_between_turns_preserves_the_verified_boundary(self):
        code, result = self.run_case('cancel-between', max_turns=2)
        self.assertEqual((code, result['state'], result['attempt']), (0, 'canceled', 1))
        methods = [name for name, _ in self.server.methods]
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertNotIn('turn/interrupt', methods)
        self.assertNotIn('command/exec', methods)
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            capture = store.capture_evidence(result['task'], 1)
            self.assertEqual([entry.path for entry in capture.manifest.artifacts], ['example.py'])

    def test_pilot_blocks_drift_uncertainty_or_budget_exhaustion(self):
        cases = {
            'history-drift': ('prior-native-turn-history-changed', 1),
            'deadline-between': ('experimental-time-budget', 1),
            'config-between': ('native-permission-definition-mismatch', 1),
            'unreceipted-between': ('workspace-change-without-native-receipt', 1),
            'test-timeout': ('approved-native-test-failed', 1),
            'unfinished': ('native-completion-paths-missing', 2),
            'reply-lost': ('rpc-or-event-timeout', 2),
        }
        for case, (reason, attempts) in cases.items():
            with self.subTest(case=case), patch.dict(os.environ, {'XDG_STATE_HOME': str(self.root / case)}):
                code, result = self.run_case(case, max_turns=2)
                self.assertEqual((code, result['state'], result['failure'], result['attempt']),
                                 (1, 'blocked', reason, attempts))
                self.assertEqual([name for name, _ in self.server.methods].count('turn/start'), attempts)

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

    def observation_fixture(self):
        status, output = self.run_case('limit')
        self.assertEqual(output['execution']['observation'], 'not-scheduled-scope-or-read-approval-unverified')
        self.assertEqual((status, output['state'], output['wake_due_at']), (0, 'waiting', None))
        self.assertFalse(self.server.running)
        store = self.enterContext(closing(OfflineTaskStore(self.db, existing_only=True)))
        task = store.get(output['task'], 1)
        request, fixture = self.approved_observation(task)
        return store, task, request, fixture

    def approved_observation(self, task):
        from dataclasses import asdict
        from continuum.portability import fingerprint
        from continuum.quota_observer import ShadowObserver
        from continuum.systemd_wake import ClockStamp
        from experiments.live.native_observation import FixtureScope, NativeObservation, ReadApproval, scope_digest
        from test_codex_quota_shadow import result as quota_result

        now = task.updated_at
        stamp = ClockStamp('a' * 32, now * 10**9, 20 * 10**9)
        scope = FixtureScope('native-id', task.binding.account_ref, 'fixture-model', task.binding.session_id,
                             (300, 10080))
        shadow = self.db.parent / 'shadow.db'
        with closing(ShadowObserver(shadow)) as observer:
            observer.bind(scope.provider_account, scope.model, scope.thread, now)
            ticket = observer.claim(now)
            self.assertTrue(observer.ingest(ticket, quota_result(
                short_reset=now + 200, long_reset=now + 400), now))
        fixture = self.db.parent / 'probe'
        fixture.mkdir(mode=0o700)
        (fixture / 'scope.json').write_text(json.dumps(asdict(scope)))
        (fixture / 'reply.json').write_text(json.dumps({'id': 5, 'result': quota_result(
            short=1, long=5, short_reset=now + 1300, long_reset=now + 2300)}))
        approval = ReadApproval(fingerprint(task), scope_digest(scope), now + 620, True)
        return NativeObservation(shadow, scope, approval, stamp), fixture

    @staticmethod
    def observation_clock(stamp, seconds, *, boot=None):
        from continuum.systemd_wake import ClockStamp
        return ClockStamp(boot or stamp.boot, stamp.wall_ns + seconds * 10**9,
                          stamp.boottime_ns + seconds * 10**9)

    def test_native_runtime_hands_off_only_after_its_server_stops(self):
        reserve = native.NativeRun.reserve_observation

        def provide_approved_fixture(run, parked):
            self.assertFalse(self.server.running)
            self.assertIsNotNone(parked.checkpoint_digest)
            run.observation, _ = self.approved_observation(parked)
            return reserve(run, parked)

        with patch.object(native.NativeRun, 'reserve_observation', provide_approved_fixture):
            code, result = self.run_case('limit')
        self.assertEqual((code, result['state'], result['execution']['observation']),
                         (0, 'waiting', 'read-wake-scheduled-offline'))
        self.assertIsNotNone(result['next_recheck_at'])
        self.assertIsNone(result['next_resume_at'])

    def integrated_fixture(self, *, canary=True, quota=True, second=False, hint=None):
        from continuum.portability import fingerprint
        from continuum.quota_observer import AccountReadGrant, ShadowObserver
        from continuum.systemd_wake import ClockStamp
        from experiments.live.native_observation import AdvisoryFixtureScope, IntegratedObservation
        from test_codex_quota_shadow import result as quota_result

        command = self.command + ['--max-turns', '2', '--experimental-continuity', '--task-ttl-seconds', '1200']
        if quota:
            command.append('--allow-quota-read')
        if canary:
            command.append('--allow-canary')
        if hint is not None:
            command.append('--allow-initial-quota-read')
        code, spec = self.cli(command + ['--preview'])
        self.assertEqual(code, 0)
        self.assertEqual(spec['continuity']['mode'], 'offline-rehearsal')
        with patch.object(native, 'native_environment') as authenticate:
            self.assertEqual(self.cli(command + ['--approve', spec['approval']]), (1, None))
            authenticate.assert_not_called()
        del spec['state'], spec['approval']
        self.db.parent.mkdir(parents=True, mode=0o700)
        root = Path(spec['workspace']).parent
        root.mkdir(mode=0o700)
        workspace = native.managed_workspace(spec, root, deadline=monotonic() + 10)
        options = spec | {'baseline': asdict(capture_workspace(workspace, (), explicitly_authorized=True))}
        fixture = root / 'fixture-replies'
        fixture.mkdir(mode=0o700)
        reserve = native.NativeRun.reserve_observation

        def handoff(run, parked):
            self.assertFalse(self.server.running)
            now = parked.updated_at
            stamp = ClockStamp('a' * 32, now * 10**9, 20 * 10**9)
            account = {'account': {'type': 'chatgpt'}, 'workspaceRouting': {'chatgptAccountId': 'native-id'}}
            witness = AdvisoryFixtureScope(account, 'isolated-fixture-reader', parked.binding.account_ref,
                                           parked.binding.config_fingerprint)
            shadow = root / 'shadow.db'
            hint_result = quota_result(short_reset=now + 200, long_reset=now + 400)
            if hint in (None, 'cached'):
                with closing(ShadowObserver(shadow)) as observer:
                    scope, authority = observer.advisory_scope(account, witness.auth_generation)
                    read = AccountReadGrant(scope.account_ref, authority, now, now + 20, True)
                    identity = {'account_receipt': account, 'auth_generation': witness.auth_generation}
                    ticket = observer.claim_advisory(read, now, **identity)
                    self.assertTrue(observer.ingest_advisory(ticket, read, hint_result, now, **identity))
            (fixture / 'scope.json').write_text(json.dumps(asdict(witness)))
            if hint == 'read':
                (fixture / 'hint.json').write_text(json.dumps({'id': 5, 'result': hint_result}))
            if hint == 'no-reset':
                (fixture / 'hint.json').write_text(json.dumps({'id': 5, 'result': quota_result(
                    short_reset=None, long_reset=None)}))
            if hint == 'wrong-account':
                (fixture / 'hint.json').write_text(json.dumps({'id': 5, 'result': hint_result | {'accountId': 'foreign'}}))
            (fixture / 'reply.json').write_text(json.dumps({'id': 5, 'result': quota_result(
                short=1, long=1, short_reset=now + 1300, long_reset=now + 3000) | {'ordinaryUsageAllowed': True}}))
            capture = run.store.capture_evidence(*native.key(parked))
            (fixture / 'canary.json').write_text(json.dumps({
                'thread': parked.binding.session_id, 'binding': fingerprint(parked.binding),
                'checkpoint': parked.checkpoint_digest, 'history': capture.native_history_ref,
                'request': parked.contract.request_digest, 'deniedTurn': 'test-turn',
                'start': {'id': 3, 'result': {'turn': {'id': 'fixture-one-shot', 'status': 'inProgress'}}},
                'terminal': {'threadId': parked.binding.session_id, 'id': 'fixture-one-shot',
                             'status': 'completed', 'idle': True, 'unsettled_effects': 0},
                'files': {'example.py': 'VALUE = 2\n', 'note.md': 'Updated'},
                'effects': [{'path': 'note.md', 'status': 'completed'}],
                'test': {'selector': 'test_example.py', 'exitCode': 0, 'stderr': 'Ran 2 tests in 0.010s\n\nOK\n'},
            }))
            run.observation = IntegratedObservation(shadow, witness, stamp,
                                                    hint_reply=fixture / 'hint.json' if hint is not None else None)
            self.integrated_stamp = stamp
            return reserve(run, parked)

        @asynccontextmanager
        async def transport(_command, _environment, run, **_kwargs):
            self.server = NativeScenario(run, 'partial-limit' if second else 'limit', None)
            try:
                yield self.server
            finally:
                self.server.running = False
                run.report['server_process_group_empty'] = True

        with closing(OfflineTaskStore(self.db)) as store, owner(self.db):
            run = native.NativeRun(store, options, root)
            run.context = native.committed_context(workspace, spec['source_head'], tuple(spec['paths']))
            with (patch.object(native, 'running_server', new=transport),
                  patch.object(native.NativeRun, 'reserve_observation', handoff), redirect_stderr(StringIO())):
                result = native.run_owned(run, root.name, '/usr/bin/python3', self.auth, native.execute)
        self.assertEqual(result['state'], 'waiting', result)
        return result, fixture, self.integrated_stamp

    def live_continuity_fixture(self, *, initial_permission=None, scheduled_permission=None,
                                registration_failure=False):
        from continuum.quota_observer import AccountReadGrant, ShadowObserver
        from continuum.systemd_wake import SystemdWake, unit_id
        from experiments.live import native_live_continuity as live
        from test_codex_quota_shadow import result as quota_result

        account = {'account': {'type': 'chatgpt'}, 'workspaceRouting': {'chatgptAccountId': 'native-id'}}
        calls = []
        timers = []

        async def observe(binary, auth, root, observer, deadline, report, **kwargs):
            self.assertFalse(self.server.running)
            now = live.timestamp()
            calls.append(now)
            routing = {'account_receipt': account, 'auth_generation': kwargs['observation_generation']}
            scope, authority = observer.advisory_scope(**routing)
            self.assertEqual(kwargs['expected_account'], scope.account_ref)
            self.assertEqual(kwargs['expected_credential'], native.authority_ref(self.auth))
            grant = AccountReadGrant(scope.account_ref, authority, now, now + 20, True)
            ticket = observer.claim_advisory(grant, now, **routing)
            data = quota_result(short=100 if len(calls) == 1 else 1, long=5,
                                short_reset=now + 200, long_reset=now + 400)
            permission = initial_permission if len(calls) == 1 else scheduled_permission
            if permission is not None:
                data['ordinaryUsageAllowed'] = permission
            else:
                data.pop('ordinaryUsageAllowed', None)
            self.assertTrue(observer.ingest_advisory(ticket, grant, data, now, **routing))

        @asynccontextmanager
        async def transport(_command, _environment, run, **_kwargs):
            self.server = NativeScenario(run, 'limit', None)
            self.server.account_receipt = account
            original_ask = self.server.ask

            async def ask(method, params, seconds=25):
                response = await original_ask(method, params, seconds)
                if method == 'thread/start':
                    self.start_receipt = deepcopy(response)
                return response

            self.server.ask = ask
            try:
                yield self.server
            finally:
                self.server.running = False
                run.report['server_process_group_empty'] = True

        command = self.command + ['--max-turns', '2', '--experimental-continuity', '--task-ttl-seconds', '1200',
                                  '--activate-continuity-observation', '--allow-initial-quota-read',
                                  '--allow-quota-read', '--allow-canary']
        code, spec = self.cli(command + ['--preview'])
        self.assertEqual((code, spec['continuity']['mode']), (0, 'experimental-observation'))
        self.enterContext(patch.object(live, 'native_auth', return_value=self.auth))
        self.enterContext(patch.object(live, 'verify_runtime', return_value=('/usr/bin/python3', self.auth)))
        self.enterContext(patch.object(live, 'observe', new=observe))

        def register(_store, *args):
            if registration_failure:
                raise subprocess.CalledProcessError(1, 'systemd-run')
            timers.append(args)

        with (patch.object(native, 'native_environment', return_value=('/usr/bin/python3', self.auth)),
              patch.object(native, 'running_server', new=transport),
              patch.object(live, '_register', side_effect=register)):
            code, observed = self.cli(command + ['--approve', spec['approval']])
        self.assertEqual((code, observed['state'], observed['hint_reads_remaining']), (0, 'waiting', 0), observed)
        if registration_failure:
            self.assertEqual((len(calls), len(timers)), (1, 0))
            return observed
        self.assertEqual((len(calls), len(timers)), (1, 1))
        parked, stamp, _ = timers[0]
        with closing(OfflineTaskStore(self.db)) as store:
            ticket, _ = SystemdWake(store, observation_only=True).scheduler._entry(parked, stamp.now)
        due = self.observation_clock(stamp, ticket.due_at - stamp.now)
        self.enterContext(patch.dict(os.environ, {'PATH': os.defpath}))
        self.enterContext(patch.object(live, 'timestamp', return_value=due.now))
        return observed['task'], (self.db, unit_id(ticket), stamp, due), calls, account, ticket

    def test_separate_handoff_requires_fresh_approved_rollover_and_does_not_replay(self):
        from continuum.runtime import native_canary as canary, native_live_continuity as live
        task_id, callback_args, calls, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        with (patch.object(canary, 'AUTOMATIC_HANDOFF_ENABLED', True),
              patch.object(canary, 'LIVE_CANARY_ENABLED', True),
              patch.object(canary, 'timestamp', return_value=callback_args[-1].now),
              patch.object(canary, '_queue_worker') as queue):
            self.assertEqual(live.callback(*callback_args), 'advisory-observed')
            queue.assert_called_once_with(self.db, task_id, 1, ticket.revision)
            live.callback(*callback_args)
            queue.assert_called_once()
        self.assertEqual(len(calls), 2)
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            self.assertEqual(store.get(task_id, 1).attempt, 1)

    def test_automatic_handoff_blocks_without_correlated_reset(self):
        from continuum.runtime import native_canary as canary, native_live_continuity as live
        task_id, callback_args, _, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        with (patch.object(canary, 'AUTOMATIC_HANDOFF_ENABLED', True),
              patch.object(canary, 'LIVE_CANARY_ENABLED', True),
              patch.object(canary, 'timestamp', return_value=callback_args[-1].now),
              patch.object(live, 'reset_observed', return_value=False),
              patch.object(canary, '_queue_worker') as queue):
            self.assertEqual(live.callback(*callback_args), 'advisory-observed')
            queue.assert_not_called()

    def test_handoff_failure_keeps_checkpoint_and_closes_uncertain_execution(self):
        from continuum.runtime import native_canary as canary, native_live_continuity as live
        task_id, callback_args, _, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        with (patch.object(canary, 'AUTOMATIC_HANDOFF_ENABLED', True),
              patch.object(canary, 'LIVE_CANARY_ENABLED', True),
              patch.object(canary, 'timestamp', return_value=callback_args[-1].now),
              patch.object(canary, '_queue_worker', side_effect=subprocess.TimeoutExpired('systemd-run', 5)) as queue):
            self.assertEqual(live.callback(*callback_args), 'advisory-observed')
            self.assertFalse(canary.handoff_approved(self.db, task_id, 1, ticket.revision))
            queue.assert_called_once()
        with patch('continuum.runtime.experimental_runtime.timestamp', return_value=callback_args[-1].now):
            _, status = self.cli(['status', '--task', task_id])
        self.assertTrue(status['checkpoint_present'])
        self.assertEqual((status['last_continuity_outcome'], status['canary_turns_remaining']),
                         ('canary-worker-handoff-unverified', 0))

    def test_timer_registration_failure_supersedes_successful_hint(self):
        failed = self.live_continuity_fixture(registration_failure=True)
        self.assertTrue(failed['checkpoint_present'])
        self.assertTrue(failed['manual_recovery_required'])
        self.assertIsNone(failed['next_recheck_at'])
        self.assertEqual((failed['quota_reads_remaining'], failed['canary_turns_remaining']), (0, 0))
        code, status = self.cli(['status', '--task', failed['task']])
        self.assertEqual((code, status['state'], status['last_continuity_outcome']),
                         (0, 'waiting', 'advisory-timer-registration-failed'))

    def preapprove_canary(self, task_id, ticket, *, valid_after_due=120):
        from continuum.systemd_wake import SystemdWake
        expires_at = ticket.due_at + valid_after_due
        command = ['canary-approval', '--task', task_id, '--generation', '1',
                   '--revision', str(ticket.revision), '--seconds', '30',
                   '--expires-at', str(expires_at)]
        with patch('experiments.live.native_canary.timestamp', return_value=ticket.due_at):
            self.assertEqual(self.cli(command + ['--preview']), (1, None))
        with patch('experiments.live.native_canary.timestamp', return_value=ticket.due_at - 1):
            code, preview = self.cli(command + ['--preview'])
            self.assertEqual(code, 0)
            self.assertEqual((preview['booked_revision'], preview['checkpoint'], preview['wake'],
                              preview['turns'], preview['seconds'], preview['expires_at'],
                              preview['live_execution_enabled']),
                             (ticket.revision, ticket.checkpoint_digest, ticket.wake_id, 1, 30, expires_at, False))
            self.assertEqual(self.cli(command + ['--approve', 'wrong']), (1, None))
            changed = ['31' if arg == '30' else arg for arg in command]
            self.assertEqual(self.cli(changed + ['--approve', preview['approval']]), (1, None))
            simpler = ['canary-approval', '--task', task_id, '--seconds', '30',
                       '--valid-after-read', str(valid_after_due)]
            self.assertEqual(self.cli(simpler + ['--preview']), (0, preview))
            code, confirmed = self.cli(simpler + ['--approve', preview['approval']])
            self.assertEqual((code, confirmed['state']), (0, 'approved'))
            self.assertEqual(self.cli(command + ['--approve', preview['approval']]), (1, None))
        with closing(OfflineTaskStore(self.db)) as store:
            task = store.get(task_id, 1)
            self.assertEqual(SystemdWake(store, observation_only=True).scheduler._entry(task, ticket.due_at)[0],
                             ticket)
        return preview

    def canary_worker_args(self, task_id, booked_revision):
        return ['--db', str(self.db), '--task', task_id, '--generation', '1',
                '--booked-revision', str(booked_revision)]

    def run_canary_worker_fixture(self, task_id, booked_revision, now, *, outcome='unfinished'):
        inputs = self.root / 'canary-transport.json'
        output = self.root / 'canary-rpc-methods.json'
        inputs.write_text(json.dumps({'turns': self.server.turns, 'start_receipt': self.start_receipt,
                                      'account_receipt': self.server.account_receipt, 'auth': str(self.auth)}))
        output.unlink(missing_ok=True)
        body = """
from contextlib import asynccontextmanager
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

from experiments.live import native_canary as canary, native_workspace as native
from test_native_workspace import NativeScenario

inputs, output, now, outcome, *argv = sys.argv[1:]
fixture = json.loads(Path(inputs).read_text())
clock = int(now)
original_turn = canary.CanaryRun.run_turn

async def run_turn(self, server, *, reserved):
    global clock
    if outcome == 'expire-before-send':
        clock += 2
    return await original_turn(self, server, reserved=reserved)

@asynccontextmanager
async def transport(_command, _environment, run, **_kwargs):
    server = NativeScenario(run, outcome, None)
    server.turns = deepcopy(fixture['turns'])
    server.account_receipt = fixture['account_receipt']
    original_ask = server.ask

    async def ask(method, params, seconds=25):
        if method == 'thread/resume':
            server.methods.append((method, params))
            assert params == {'threadId': run.thread_id}
            returned = deepcopy(fixture['start_receipt'])
            returned['thread']['turns'] = deepcopy(server.turns)
            return returned
        return await original_ask(method, params, seconds)

    server.ask = ask
    try:
        yield server
    finally:
        Path(output).write_text(json.dumps([method for method, _ in server.methods]))
        run.report['server_process_group_empty'] = True

# Every authenticated transport is replaced before opening the worker. Only
# state and its durable approval come from the original process.
with (patch.object(canary, 'LIVE_CANARY_ENABLED', True),
      patch.object(canary, 'timestamp', side_effect=lambda: clock),
      patch('experiments.live.experimental_runtime.timestamp', side_effect=lambda: clock),
      patch.object(canary.CanaryRun, 'run_turn', new=run_turn),
      patch.object(canary, 'verify_runtime', return_value=('/usr/bin/python3', Path(fixture['auth']))),
      patch.object(native, 'running_server', new=transport)):
    raise SystemExit(canary.main(argv))
"""
        project = Path(__file__).resolve().parents[1]
        process = subprocess.run([sys.executable, '-B', '-c', body, str(inputs), str(output), str(now), outcome,
                                  *self.canary_worker_args(task_id, booked_revision)],
                                 env=dict(os.environ, PYTHONPATH=os.pathsep.join((str(project), str(project / 'tests')))),
                                 cwd=project, capture_output=True, text=True, timeout=10)
        self.assertIn(process.returncode, (0, 1))
        methods = json.loads(output.read_text()) if output.exists() else []
        return process.returncode, json.loads(process.stdout)['state'], methods

    def test_live_callback_and_approved_canary_use_disjoint_authority(self):
        from continuum.lifecycle import Action
        from continuum.portability import fingerprint
        from continuum.quota_observer import ShadowObserver
        from continuum.store import OfflineTaskStore
        from experiments.live import native_canary as canary, native_live_continuity as live

        task_id, args, calls, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        self.assertEqual(self.run_canary_worker_fixture(task_id, ticket.revision, args[-1].now),
                         (1, 'blocked', []))
        self.assertIn('--property=TimeoutStartSec=29s', live._systemd_command(ticket, args[2], self.db))
        self.assertEqual(live.callback(*args), 'advisory-observed')
        self.assertEqual(live.callback(*args), 'wake-unavailable')
        self.assertEqual(len(calls), 2)
        db = self.db
        self.assertEqual(len(self.server.turns), 1)
        with closing(OfflineTaskStore(db)) as store:
            task = store.get(task_id, 1)
            record = request_record(store, task)
            self.assertIsNone(store.pending_wake(task_id, 1))
            with closing(ShadowObserver(Path(record['session_root']) / 'advisory.db')) as observer:
                sample = observer.view(args[-1].now)
                self.assertIsNone(sample['ordinary_usage_allowed'])
                self.assertIsNone(sample['eligible_to_resume'])
            with self.assertRaisesRegex(ContractError, 'disabled'):
                canary.execute_approved(db, task_id, 1, ticket.revision)
            with self.assertRaisesRegex(ContractError, 'separate atomic execution'):
                store.apply(canary.bound_event(task, Action.CANARY_TURN, args[-1].now,
                                          evidence_ref='live-canary:' + fingerprint(task)))

        project = Path(__file__).resolve().parents[1]
        disabled = subprocess.run([sys.executable, '-B', '-m', 'experiments.live.native_canary',
                                   *self.canary_worker_args(task_id, ticket.revision)],
                                  cwd=project, capture_output=True, text=True, timeout=10)
        self.assertEqual((disabled.returncode, json.loads(disabled.stdout)), (1, {'state': 'disabled'}))
        self.assertEqual(self.run_canary_worker_fixture(task_id, ticket.revision + 1, args[-1].now),
                         (1, 'blocked', []))
        self.assertEqual(self.run_canary_worker_fixture(task_id, ticket.revision, args[-1].now + 61),
                         (1, 'blocked', []))
        code, state, methods = self.run_canary_worker_fixture(task_id, ticket.revision, args[-1].now)
        self.assertEqual((code, state), (0, 'completed'))
        self.assertEqual(methods.count('thread/resume'), 1)
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertEqual(methods.count('command/exec'), 1)
        self.assertLess(methods.index('thread/resume'), methods.index('turn/start'))
        self.assertLess(methods.index('turn/start'), methods.index('command/exec'))
        self.assertEqual(self.run_canary_worker_fixture(task_id, ticket.revision, args[-1].now),
                         (1, 'blocked', []))
        with closing(OfflineTaskStore(db)) as store:
            current = store.get(task_id, 1)
            self.assertEqual((current.attempt, current.binding, current.checkpoint_digest),
                             (2, task.binding, task.checkpoint_digest))
            self.assertFalse(store.db.execute('SELECT 1 FROM leases').fetchone())

    def test_canary_worker_refuses_advisory_that_expires_before_send(self):
        from experiments.live import native_live_continuity as live
        task_id, args, _, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        self.assertEqual(live.callback(*args), 'advisory-observed')
        code, state, methods = self.run_canary_worker_fixture(
            task_id, ticket.revision, args[-1].now + 59, outcome='expire-before-send')
        self.assertEqual((code, state), (1, 'blocked'))
        self.assertEqual(methods.count('thread/resume'), 1)
        self.assertNotIn('turn/start', methods)
        with closing(OfflineTaskStore(self.db)) as store:
            self.assertEqual(store.get(task_id, 1).attempt, 2)
        self.assertEqual(self.run_canary_worker_fixture(task_id, ticket.revision, args[-1].now + 59),
                         (1, 'blocked', []))

    def test_canary_worker_keeps_failed_independent_completion_blocked(self):
        from experiments.live import native_live_continuity as live
        task_id, args, _, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        self.assertEqual(live.callback(*args), 'advisory-observed')
        code, state, methods = self.run_canary_worker_fixture(
            task_id, ticket.revision, args[-1].now, outcome='test-fails')
        self.assertEqual((code, state), (1, 'blocked'))
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertEqual(methods.count('command/exec'), 1)
        with closing(OfflineTaskStore(self.db)) as store:
            self.assertIsNone(store.get(task_id, 1).completion_ref)
        self.assertEqual(self.run_canary_worker_fixture(task_id, ticket.revision, args[-1].now),
                         (1, 'blocked', []))

    def test_live_callback_retains_unresolved_denial_and_ceases_on_replay(self):
        from experiments.live import native_canary as canary, native_live_continuity as live
        task_id, args, calls, _, ticket = self.live_continuity_fixture(initial_permission=False)
        self.preapprove_canary(task_id, ticket)
        self.assertEqual(live.callback(*args), 'advisory-denied')
        self.assertEqual(live.callback(*args), 'wake-unavailable')
        self.assertEqual(len(calls), 2)
        with closing(OfflineTaskStore(self.db)) as store:
            with self.assertRaisesRegex(ContractError, 'live-advisory-required'):
                canary._reserve(store, store.get(task_id, 1), args[-1].now)

    def test_live_explicit_denial_blocks_a_preapproved_canary(self):
        from experiments.live import native_canary as canary, native_live_continuity as live
        task_id, args, _, _, ticket = self.live_continuity_fixture(scheduled_permission=False)
        self.preapprove_canary(task_id, ticket)
        self.assertEqual(live.callback(*args), 'advisory-denied')
        with closing(OfflineTaskStore(self.db)) as store:
            with self.assertRaisesRegex(ContractError, 'live-advisory-required'):
                canary._reserve(store, store.get(task_id, 1), args[-1].now)

    def test_stale_advisory_blocks_an_unexpired_canary_approval(self):
        from experiments.live import native_canary as canary, native_live_continuity as live
        task_id, args, _, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        self.assertEqual(live.callback(*args), 'advisory-observed')
        with closing(OfflineTaskStore(self.db)) as store:
            task = store.get(task_id, 1)
            with store.transaction(write=False):
                canary._eligible(store, task, args[-1].now + 60)
            with self.assertRaisesRegex(ContractError, 'advisory-denied-stale-or-unverified'):
                canary._reserve(store, task, args[-1].now + 61)
            self.assertEqual(store.get(task_id, 1), task)

    def test_expired_canary_approval_blocks_a_fresh_advisory(self):
        from experiments.live import native_canary as canary, native_live_continuity as live
        task_id, args, _, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket, valid_after_due=15)
        self.assertEqual(live.callback(*args), 'advisory-observed')
        with closing(OfflineTaskStore(self.db)) as store:
            task = store.get(task_id, 1)
            with self.assertRaisesRegex(ContractError, 'approval-expired-or-changed'):
                canary._reserve(store, task, args[-1].now + 15)
            self.assertEqual(store.get(task_id, 1), task)

    def test_successful_read_cannot_supply_missing_canary_approval(self):
        from experiments.live import native_canary as canary, native_live_continuity as live
        task_id, args, _, _, ticket = self.live_continuity_fixture()
        self.assertEqual(live.callback(*args), 'advisory-observed')
        with closing(OfflineTaskStore(self.db)) as store:
            task = store.get(task_id, 1)
            with self.assertRaisesRegex(ContractError, 'confirmation-required'):
                canary._reserve(store, task, args[-1].now)
            with self.assertRaisesRegex(ContractError, 'booking-changed'):
                canary.operator_approval(store, task, revision=ticket.revision, seconds=30,
                                         expires_at=ticket.due_at + 120, confirmation=None)

    def test_live_callback_expiry_retires_wake_without_a_read(self):
        from experiments.live import native_live_continuity as live
        task_id, args, calls, _, ticket = self.live_continuity_fixture()
        expired = self.observation_clock(args[2], ticket.expires_at - args[2].now)
        self.assertEqual(live.callback(*args[:-1], expired), 'live-advisory-read-expired')
        self.assertEqual(live.callback(*args), 'wake-unavailable')
        self.assertEqual(len(calls), 1)
        with closing(OfflineTaskStore(self.db)) as store:
            self.assertIsNone(store.pending_wake(task_id, 1))
            self.assertFalse(store.db.execute('SELECT 1 FROM leases').fetchone())

    def test_live_callback_response_loss_consumes_permission_and_creates_no_candidate(self):
        from experiments.live import native_canary as canary, native_live_continuity as live
        task_id, args, calls, _, ticket = self.live_continuity_fixture()
        self.preapprove_canary(task_id, ticket)
        with patch.object(live, 'observe', side_effect=TimeoutError) as attempt:
            self.assertEqual(live.callback(*args), 'advisory-read-unverified')
            self.assertEqual(live.callback(*args), 'wake-unavailable')
            self.assertEqual(attempt.await_count, 1)
        self.assertEqual(len(calls), 1)
        with closing(OfflineTaskStore(self.db)) as store:
            task = store.get(task_id, 1)
            with self.assertRaisesRegex(ContractError, 'live-advisory-required'):
                canary._reserve(store, task, args[-1].now)
            self.assertEqual(task.attempt, 1)

    def test_integrated_fixture_reopens_after_foreground_expiry_and_consumes_one_canary(self):
        from continuum.lease import LeaseCoordinator
        from continuum.quota_observer import ShadowObserver
        from continuum.systemd_wake import SystemdWake, unit_id

        result, fixture, stamp = self.integrated_fixture()
        due = result['next_recheck_at']
        self.assertLess(result['foreground_expires_at'], due)
        self.assertLess(due, result['task_expires_at'])
        self.assertTrue(result['manual_recovery_required'])
        project = Path(__file__).resolve().parents[1]
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            host = SystemdWake(store, observation_only=True)
            ticket, = host.scheduler.snapshot(stamp.now).future
            self.assertIn(unit_id(ticket), host.units(stamp, self.db, Path(sys.executable),
                                                      project, fixture=fixture)[0].content)
        code = """
from pathlib import Path
from continuum.systemd_wake import ClockStamp, SECOND
from experiments.live.native_observation import callback
import sys
db, fixture, token, boot, wall, mono, due = sys.argv[1:]
projected = ClockStamp(boot, int(wall), int(mono))
current = ClockStamp(boot, int(due) * SECOND, int(mono) + int(due) * SECOND - int(wall))
print(callback(Path(db), Path(fixture), token, projected, current))
"""
        args = [sys.executable, '-c', code, str(self.db), str(fixture), unit_id(ticket),
                stamp.boot, str(stamp.wall_ns), str(stamp.boottime_ns), str(due)]
        self.assertEqual(subprocess.check_output(args, cwd=project, text=True, timeout=5).strip(),
                         'canary-fixture-completed')
        self.assertEqual(subprocess.check_output(args, cwd=project, text=True, timeout=5).strip(), 'wake-unavailable')
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            task = store.get(result['task'], 1)
            self.assertEqual((task.state.value, task.attempt, task.checkpoint_digest),
                             ('waiting', 1, ticket.checkpoint_digest))
            self.assertIsNone(LeaseCoordinator(store).current(*native.key(task)))
        status = self.cli(['status', '--task', result['task']])[1]
        self.assertEqual((status['quota_reads_remaining'], status['canary_turns_remaining'],
                          status['next_recheck_at'], status['last_continuity_outcome'], status['auto_resume']),
                         (0, 0, None, 'canary-fixture-completed', False))
        with closing(ShadowObserver(fixture.parent / 'shadow.db')) as shadow:
            self.assertIsNone(shadow.view(due)['eligible_to_resume'])

    def test_integrated_fixture_blocks_denial_incomplete_terminal_and_account_drift(self):
        from continuum.systemd_wake import SystemdWake, unit_id
        from experiments.live.native_observation import callback

        for kind, verdict in (('denial', 'advisory-denied'), ('incomplete', 'canary-fixture-unverified'),
                              ('drift', 'read-scope-unverified'), ('fixture-rejection', 'canary-provider-rejected'),
                              ('invalid-artifact', 'canary-fixture-unverified'), ('expired', 'wake-unavailable'),
                              ('canceled', 'wake-unavailable'), ('read-only', 'advisory-observed'),
                              ('turn-cap', 'canary-turn-budget-exhausted')):
            with self.subTest(kind=kind), patch.dict(os.environ, {'XDG_STATE_HOME': str(self.root / kind)}):
                self.db = self.root / kind / 'continuum' / 'tasks.db'
                result, fixture, stamp = self.integrated_fixture(canary=kind != 'read-only', second=kind == 'turn-cap')
                seconds = result['next_recheck_at'] - stamp.now
                if kind == 'expired':
                    seconds = result['task_expires_at'] - stamp.now
                elif kind in ('read-only', 'turn-cap', 'canceled'):
                    (fixture / 'canary.json').unlink()
                else:
                    target = fixture / {'denial': 'reply.json', 'drift': 'scope.json'}.get(kind, 'canary.json')
                    data = json.loads(target.read_text())
                    if kind == 'denial':
                        data['result']['ordinaryUsageAllowed'] = False
                    elif kind == 'drift':
                        data['config_fingerprint'] = 'changed'
                    elif kind == 'fixture-rejection':
                        data['start'] = {'id': 3, 'error': {'code': -32000, 'message': 'fixture',
                                                          'data': {'codexErrorInfo': 'usageLimitExceeded'}}}
                    elif kind == 'invalid-artifact':
                        data['files']['example.py'] = 'unexpected'
                    else:
                        del data['terminal']
                    target.write_text(json.dumps(data))
                with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
                    ticket, = SystemdWake(store, observation_only=True).scheduler.snapshot(stamp.now).future
                if kind == 'canceled':
                    code, status = self.cli(['cancel', '--task', result['task'], '--confirm'])
                    self.assertEqual((code, status['state']), (0, 'canceled'))
                current = self.observation_clock(stamp, seconds)
                self.assertEqual(callback(self.db, fixture, unit_id(ticket), stamp, current), verdict)

    def test_integrated_fixture_keeps_the_checkpoint_if_the_read_was_not_approved(self):
        result, _, _ = self.integrated_fixture(canary=False, quota=False)
        self.assertTrue(result['checkpoint_present'])
        self.assertIsNone(result['next_recheck_at'])
        self.assertEqual(result['quota_reads_remaining'], 0)
        self.assertEqual(result['execution']['observation'], 'integrated-read-not-approved')

    def test_integrated_initial_and_scheduled_reads_have_distinct_durable_allowances(self):
        from continuum.systemd_wake import SystemdWake, unit_id
        from experiments.live.native_observation import callback

        for hint, consumed in (('cached', False), ('read', True)):
            with self.subTest(hint=hint), patch.dict(os.environ, {'XDG_STATE_HOME': str(self.root / hint)}):
                self.db = self.root / hint / 'continuum' / 'tasks.db'
                result, fixture, stamp = self.integrated_fixture(canary=False, hint=hint)
                self.assertEqual((result['hint_reads_remaining'], result['quota_reads_remaining']), (0, 1))
                with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
                    journal = store.history(result['task'], 1)
                    self.assertEqual(any('hint-read-consumed' in row['payload'] for row in journal), consumed)
                    ticket, = SystemdWake(store, observation_only=True).scheduler.snapshot(stamp.now).future
                current = self.observation_clock(stamp, ticket.due_at - stamp.now)
                args = self.db, fixture, unit_id(ticket), stamp, current
                self.assertEqual(callback(*args), 'advisory-observed')
                self.assertEqual(callback(*args), 'wake-unavailable')
                status = self.cli(['status', '--task', result['task']])[1]
                self.assertEqual((status['hint_reads_remaining'], status['quota_reads_remaining']), (0, 0))

    def test_integrated_unusable_initial_hint_cannot_be_retried_or_schedule(self):
        from experiments.live.native_observation import AdvisoryFixtureScope, IntegratedObservation

        result, fixture, stamp = self.integrated_fixture(canary=False, hint='no-reset')
        self.assertEqual(result['execution']['observation'], 'initial-advisory-reset-hint-unverified')
        self.assertIsNone(result['next_recheck_at'])
        (fixture / 'hint.json').unlink()
        scope = AdvisoryFixtureScope(**json.loads((fixture / 'scope.json').read_text()))
        request = IntegratedObservation(fixture.parent / 'shadow.db', scope, stamp, hint_reply=fixture / 'hint.json')
        with closing(OfflineTaskStore(self.db, existing_only=True)) as store:
            task = store.get(result['task'], 1)
            with self.assertRaisesRegex(ContractError, 'already-closed'):
                request.refresh_hint(store, task)
            expired = self.observation_clock(stamp, task.contract.expires_at - stamp.now)
            with self.assertRaisesRegex(ContractError, 'authorization-stale'):
                IntegratedObservation(request.shadow, scope, expired, hint_reply=request.hint_reply).refresh_hint(store, task)
        code, status = self.cli(['cancel', '--task', result['task'], '--confirm'])
        self.assertEqual((code, status['hint_reads_remaining'], status['quota_reads_remaining']), (0, 0, 0))

    def test_integrated_initial_account_mismatch_spends_read_without_a_wake(self):
        result, _, _ = self.integrated_fixture(canary=False, hint='wrong-account')
        self.assertEqual((result['execution']['observation'], result['last_continuity_outcome']),
                         ('initial-advisory-account-unverified', 'hint-account-unverified'))
        self.assertEqual(result['hint_reads_remaining'], 0)
        self.assertIsNone(result['next_recheck_at'])

    def test_native_read_only_projection_and_fresh_process_callback(self):
        import shlex
        import sys
        from continuum.lease import LeaseCoordinator
        from continuum.quota_observer import ShadowObserver
        from continuum.scheduler import PullScheduler
        from continuum.systemd_wake import SystemdWake, unit_id

        store, task, request, fixture = self.observation_fixture()
        parked = request.schedule(store, task)
        now = request.stamp.now
        host = SystemdWake(store, observation_only=True)
        ticket, = host.scheduler.snapshot(now).future
        self.assertEqual(ticket.due_at, now + 460)
        self.assertLess(task.contract.expires_at, ticket.due_at)
        self.assertFalse(PullScheduler(store).snapshot(ticket.due_at).tickets)
        self.assertEqual(self.cli(['status', '--task', task.contract.task_id])[1]['next_recheck_at'], ticket.due_at)
        project = Path(__file__).resolve().parents[1]
        service, timer = host.units(request.stamp, self.db, Path(sys.executable), project, fixture=fixture)
        self.assertIn('Persistent=true', timer.content)
        self.assertIn('TimeoutStartSec=30s', service.content)
        command = next(line.split('=', 1)[1] for line in service.content.splitlines() if line.startswith('ExecStart='))
        self.assertIn(unit_id(ticket), command)
        self.assertEqual(shlex.split(command)[2], 'experiments.live.native_observation')
        current = self.observation_clock(request.stamp, 460)
        # Reconcile a fresh projection after the foreground Runtime has closed.
        self.assertEqual(host.scheduler.reconcile((ticket, ticket), current.now).remove, (ticket,))
        store.close()

        body = """
from unittest.mock import patch
from continuum.systemd_wake import ClockStamp
from experiments.live.native_observation import main
import sys
db, fixture, key, boot, wall, mono = sys.argv[1:]
current = ClockStamp(boot, int(wall) + 460 * 10**9, int(mono) + 460 * 10**9)
with patch.object(ClockStamp, 'read', return_value=current):
    raise SystemExit(main(['--db', db, '--fixture', fixture, 'callback', key, boot, wall, mono]))
"""
        args = [sys.executable, '-c', body, str(self.db), str(fixture), unit_id(ticket),
                request.stamp.boot, str(request.stamp.wall_ns), str(request.stamp.boottime_ns)]
        first = json.loads(subprocess.check_output(args, cwd=project, text=True, timeout=5))
        self.assertEqual(first['result'], 'shadow-observed')
        (fixture / 'reply.json').unlink()
        replay = json.loads(subprocess.check_output(args, cwd=project, text=True, timeout=5))
        self.assertEqual(replay['result'], 'wake-unavailable')
        with closing(OfflineTaskStore(self.db, existing_only=True)) as reopened:
            final = reopened.get(task.contract.task_id, 1)
            self.assertEqual(final.state.value, 'waiting')
            self.assertEqual(final.checkpoint_digest, parked.checkpoint_digest)
            self.assertIsNone(final.wake_ref)
            self.assertIsNone(LeaseCoordinator(reopened, observation_only=True).current(*native.key(final)))
        with closing(ShadowObserver(request.shadow)) as observer:
            view = observer.view(current.now)
            self.assertIsNone(view['eligible_to_resume'])
            self.assertIs(view['ordinary_usage_allowed'], False)
            self.assertEqual([w['status'] for w in view['windows']],
                             ['rollover-observed', 'rollover-observed'])

    def test_native_observation_requires_exact_scope_and_explicit_approval(self):
        from dataclasses import replace
        from continuum.lifecycle import ContractError
        from experiments.live.native_observation import NativeObservation, scope_digest

        store, task, request, _ = self.observation_fixture()
        approved = request.approval
        for scope in (None, replace(request.scope, provider_account='other-account'),
                      replace(request.scope, model='other-model'), replace(request.scope, thread='other-thread'),
                      replace(request.scope, credential_ref='changed-authority'), replace(request.scope, periods=(300,))):
            with self.subTest(scope=scope), self.assertRaises(ContractError):
                auth = replace(approved, scope_digest=scope_digest(scope)) if scope is not None else approved
                NativeObservation(request.shadow, scope, auth, request.stamp).schedule(store, task)
        for auth in (replace(approved, confirmed=False), replace(approved, task_digest='stale'),
                     replace(approved, expires_at=request.stamp.now + 460)):
            with self.subTest(approval=auth), self.assertRaises(ContractError):
                NativeObservation(request.shadow, request.scope, auth, request.stamp).schedule(store, task)
        self.assertIsNone(store.pending_wake(task.contract.task_id, 1))

    def test_native_observation_rejects_stale_sample_and_workspace_drift(self):
        from continuum.lifecycle import ContractError
        from experiments.live.native_observation import NativeObservation

        store, task, request, _ = self.observation_fixture()
        stale = NativeObservation(request.shadow, request.scope, request.approval,
                                  self.observation_clock(request.stamp, 301))
        with self.assertRaisesRegex(ContractError, 'native-shadow-denial-unverified'):
            stale.schedule(store, task)
        (self.server.trial.workspace / 'note.md').write_text('Concurrent mutation.\n')
        with self.assertRaises(ContractError):
            request.schedule(store, task)
        self.assertIsNone(store.pending_wake(*native.key(task)))

    def test_native_observation_rejects_reboot_expiry_and_authority_change(self):
        from dataclasses import asdict, replace
        from continuum.systemd_wake import SystemdWake, unit_id
        from experiments.live.native_observation import callback

        store, task, request, fixture = self.observation_fixture()
        request.schedule(store, task)
        host = SystemdWake(store, observation_only=True)
        ticket, = host.scheduler.snapshot(request.stamp.now).future
        token = unit_id(ticket)
        due = self.observation_clock(request.stamp, 460)
        reboot = self.observation_clock(request.stamp, 460, boot='b' * 32)
        self.assertEqual(callback(self.db, fixture, token, request.stamp,
                                  self.observation_clock(request.stamp, 459)), 'wake-unavailable')
        self.assertEqual(host.units(reboot, self.db, Path('/usr/bin/python3'), Path('/tmp'), fixture=fixture), ())
        self.assertEqual(callback(self.db, fixture, token, request.stamp, reboot), 'clock-revalidation-required')
        self.assertEqual(callback(self.db, fixture, token, request.stamp,
                                  replace(due, wall_ns=due.wall_ns + 600 * 10**9)), 'clock-revalidation-required')
        self.assertEqual(callback(self.db, fixture, token, request.stamp,
                                  self.observation_clock(request.stamp, 620)), 'wake-unavailable')
        (fixture / 'scope.json').write_text(json.dumps(asdict(replace(request.scope, credential_ref='changed'))))
        (fixture / 'reply.json').unlink()
        self.assertEqual(callback(self.db, fixture, token, request.stamp, due), 'read-scope-unverified')
        self.assertEqual(callback(self.db, fixture, token, request.stamp, due), 'wake-unavailable')

    def test_cancelled_native_task_retires_shadow_wake(self):
        from continuum.lease import LeaseCoordinator
        from continuum.lifecycle import ContractError
        from continuum.systemd_wake import SystemdWake, unit_id
        from experiments.live.native_observation import callback

        store, task, request, fixture = self.observation_fixture()
        request.schedule(store, task)
        ticket, = SystemdWake(store, observation_only=True).scheduler.snapshot(request.stamp.now).future
        reads = LeaseCoordinator(store, observation_only=True)
        lease = reads.claim(ticket, ticket.due_at)
        self.assertIsNotNone(lease)
        for coordinator in (LeaseCoordinator(store), reads):
            with self.assertRaises(ContractError):
                coordinator.issue(lease, ticket.due_at)
        status, task_status = self.cli(['cancel', '--task', task.contract.task_id, '--confirm'])
        self.assertEqual((status, task_status['state']), (0, 'canceled'))
        (fixture / 'reply.json').unlink()
        self.assertEqual(callback(self.db, fixture, unit_id(ticket), request.stamp,
                                  self.observation_clock(request.stamp, 460)), 'wake-unavailable')
        self.assertIsNone(reads.current(*native.key(task)))

    def test_native_read_rejected_by_provider_scope_is_not_retried(self):
        from continuum.quota_observer import ShadowObserver
        from continuum.systemd_wake import SystemdWake, unit_id
        from experiments.live.native_observation import callback

        store, task, request, fixture = self.observation_fixture()
        request.schedule(store, task)
        ticket, = SystemdWake(store, observation_only=True).scheduler.snapshot(request.stamp.now).future
        reply = fixture / 'reply.json'
        original = reply.read_bytes()
        reply.write_bytes(original.replace(b'native-id', b'other-id'))
        due = self.observation_clock(request.stamp, 460)
        args = self.db, fixture, unit_id(ticket), request.stamp, due
        self.assertEqual(callback(*args), 'shadow-scope-or-response-unverified')
        reply.write_bytes(original)
        self.assertEqual(callback(*args), 'wake-unavailable')
        with closing(ShadowObserver(request.shadow)) as observer:
            view = observer.view(due.now)
            self.assertIn('account-mismatch', view['issues'])
            self.assertIsNone(view['eligible_to_resume'])
        self.assertIsNone(store.pending_wake(task.contract.task_id, 1))

    def test_native_observation_expires_without_retiring_manual_checkpoint(self):
        from continuum.lifecycle import ContractError
        from continuum.systemd_wake import SystemdWake
        from experiments.live.native_observation import retire_observation

        store, task, request, _ = self.observation_fixture()
        parked = request.schedule(store, task)
        expiry = request.approval.expires_at
        with self.assertRaisesRegex(ContractError, 'revocation-requires-approval'):
            retire_observation(store, parked, expiry - 1, confirmed=False)
        scheduler = SystemdWake(store, observation_only=True).scheduler
        ticket, = scheduler.snapshot(expiry - 1).due
        self.assertEqual(scheduler.reconcile((ticket,), expiry).remove, (ticket,))
        self.assertIsNone(store.pending_wake(*native.key(task), at=expiry))
        final = retire_observation(store, parked, expiry, confirmed=False)
        self.assertEqual(final.state, task.state)
        self.assertEqual(final.checkpoint_digest, task.checkpoint_digest)
        self.assertIsNone(store.pending_wake(*native.key(task)))
