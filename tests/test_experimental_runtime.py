"""Exercise the CLI and durable runtime with a protocol-only App Server fixture."""

from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from continuum.__main__ import main
from continuum.lifecycle import State
from continuum.scheduler import PullScheduler
from continuum.store import OfflineTaskStore
from experiments.live import experimental_runtime as runtime
from experiments.live.execution_control_trial import FEATURES_OFF


class Scenario(runtime.ExperimentalRPC):
    def __init__(self, run, outcome, request_cancel):
        super().__init__(None, run)
        self.outcome = outcome
        self.request_cancel = request_cancel
        self.methods = []
        self.writes = []
        self.queued = []
        self.terminal_turn = None
        self.running = True

    def notice(self, method, **params):
        return {'method': method, 'params': {'threadId': 'test-thread', **params}}

    async def send(self, payload):
        self.writes.append(payload)

    async def submit(self, method, params):
        self.methods.append((method, params))
        if method == 'turn/start':
            await self.event(self.notice('turn/started', turn={'id': 'test-turn'}))
            if self.outcome != 'operator-cancel':
                self.queue_turn(params['input'])
            return 10
        if method == 'turn/interrupt':
            self.queue_turn([{'type': 'text', 'text': self.trial.options['request']}])
            return 11
        raise AssertionError(method)

    def queue_turn(self, user_content):
        items = [{'type': 'userMessage', 'id': 'prompt', 'content': user_content}]
        if self.outcome in ('completed', 'usage-limit', 'unsettled', 'invalid-completion', 'profile-drift'):
            text = '# Recovery\nCheck the workspace.\n' if self.outcome != 'invalid-completion' else '# Wrong'
            args = {'content': text}
            item = {'type': 'dynamicToolCall', 'id': 'draft', 'tool': 'submit_artifact', 'arguments': args}
            self.queued.append(self.notice('item/started', turnId='test-turn', item=dict(item, status='inProgress')))
            request = self.notice('item/tool/call', turnId='test-turn', callId='draft',
                                  tool='submit_artifact', arguments=args)
            self.queued.append(dict(request, id=91))
            if self.outcome != 'unsettled':
                item['status'] = 'completed'
                self.queued.append(self.notice('item/completed', turnId='test-turn', item=item))
                items.append(item)
        if self.outcome in ('usage-limit', 'limit-no-draft', 'unsettled', 'retry', 'other-error'):
            info = 'other' if self.outcome == 'other-error' else 'usageLimitExceeded'
            error = {'codexErrorInfo': info, 'message': 'fixture limit'}
            self.queued.append(self.notice('error', turnId='test-turn', error=error, willRetry=True))
            if self.outcome != 'retry':
                self.queued.append(self.notice('error', turnId='test-turn', error=error, willRetry=False))
            status = 'failed'
        elif self.outcome == 'operator-cancel':
            status, error = 'interrupted', None
        else:
            status, error = 'completed', None
        if self.outcome == 'foreign-effect':
            self.queued.append(self.notice('item/started', turnId='test-turn', item={'type': 'commandExecution'}))
        self.terminal_turn = {'id': 'test-turn', 'status': status, 'items': items, 'error': error}
        self.queued.append(self.notice('turn/completed', turn=dict(self.terminal_turn, items=[])))

    async def read(self, timeout):
        if not self.queued:
            raise AssertionError('unexpected fixture read')
        await self.event(self.queued.pop(0))

    async def result(self, request_id, seconds=25):
        if request_id == 11:
            return {}
        if self.outcome == 'operator-cancel':
            self.request_cancel()
        if self.outcome == 'timeout':
            self.trial.deadline = 0
        return {'turn': {'id': 'test-turn', 'status': 'inProgress'}}

    async def quiet(self, seconds=1):
        self.assert_no_more_events()

    def assert_no_more_events(self):
        if self.queued:
            raise AssertionError(self.queued)

    async def ask(self, method, params, seconds=25):
        self.methods.append((method, params))
        thread = {'id': 'test-thread', 'ephemeral': False, 'status': {'type': 'idle'}, 'turns': []}
        if method == 'config/read':
            return {'config': {'features': dict.fromkeys(FEATURES_OFF, False), 'model_provider': 'openai',
                               'web_search': 'disabled', 'approval_policy': 'never', 'sandbox_mode': 'read-only',
                               'forced_login_method': 'chatgpt'}}
        if method == 'mcpServerStatus/list':
            return {'data': [], 'nextCursor': None}
        if method == 'thread/start':
            return {'thread': thread, 'model': 'fixture-model', 'reasoningEffort': self.trial.options['effort'],
                    'modelProvider': 'openai', 'serviceTier': None, 'cwd': str(self.trial.workspace),
                    'runtimeWorkspaceRoots': [], 'approvalPolicy': 'never', 'approvalsReviewer': 'user',
                    'sandbox': {'type': 'readOnly', 'networkAccess': False},
                    'activePermissionProfile': None, 'instructionSources': []}
        if method == 'thread/read':
            if self.outcome == 'profile-drift':
                (self.trial.root / 'codex-home' / 'config.toml').write_text('changed')
            return {'thread': dict(thread, turns=[self.terminal_turn])}
        raise AssertionError(method)


class ExperimentalRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.workspace = self.root / 'checkout'
        self.workspace.mkdir()
        private = self.root / 'private'
        private.mkdir(mode=0o700)
        self.database = private / 'tasks.db'
        self.auth = private / 'fixture-auth'
        self.auth.touch()
        self.request = private / 'request.txt'
        self.request.write_text('Write the recovery note.\n')
        for args in (('init', '-q', '-b', 'main'),
                     ('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                      'commit', '--allow-empty', '-qm', 'base')):
            subprocess.run(['git', '-C', str(self.workspace), *args], check=True, capture_output=True)
        self.selection = ['--db', str(self.database), '--task', 'trial', '--generation', '1']
        self.start = ['run', '--db', str(self.database), '--experimental', '--confirm', '--task', 'trial',
                      '--workspace', str(self.workspace), '--request-file', str(self.request),
                      '--target', 'recovery.md', '--require-text', '# Recovery', '--model', 'fixture-model',
                      '--effort', 'medium']

    def cli(self, argv):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()):
            code = main(argv)
        return code, json.loads(output.getvalue()) if output.getvalue() else None

    def run_case(self, outcome):
        def cancel():
            code, status = self.cli(['status', *self.selection])
            self.assertEqual(code, 0)
            code, status = self.cli(['cancel', *self.selection, '--revision', str(status['revision']), '--confirm'])
            self.assertEqual((code, status['state']), (0, 'draining'))

        @asynccontextmanager
        async def transport(_command, _environment, run, **_kwargs):
            self.server = Scenario(run, outcome, cancel)
            try:
                yield self.server
            finally:
                self.server.running = False

        with (patch.object(runtime, 'native_environment', return_value=('unused-codex', self.auth)),
              patch.object(runtime, 'running_server', side_effect=transport)):
            return self.cli(self.start)

    def test_fresh_thread_one_turn_and_independent_publish(self):
        self.assertEqual(self.run_case('completed')[1]['state'], 'completed')
        self.assertFalse(self.server.running)
        self.assertEqual([method for method, _ in self.server.methods].count('turn/start'), 1)
        self.assertEqual([method for method, _ in self.server.methods].count('thread/start'), 1)
        self.assertEqual((self.workspace / 'recovery.md').read_text(), '# Recovery\nCheck the workspace.\n')
        self.assertEqual(self.cli(['status', '--db', str(self.database)])[1]['tasks'][0]['state'], 'completed')
        with patch.object(runtime, 'native_environment') as native:
            self.assertEqual(self.cli(self.start), (1, None))
            native.assert_not_called()

    def test_natural_limit_parks_without_a_wake_and_exports_verified_private_recovery(self):
        result = self.run_case('usage-limit')[1]
        self.assertEqual((result['state'], result['wake_due_at'], result['auto_resume']), ('waiting', None, False))
        self.assertFalse((self.workspace / 'recovery.md').exists())
        store = OfflineTaskStore(self.database, existing_only=True)
        try:
            task = store.get('trial', 1)
            evidence = store.capture_evidence('trial', 1)
            self.assertEqual(task.state, State.WAITING)
            self.assertTrue(evidence.progress_ref.startswith('draft-sha256:'))
            self.assertIsNone(store.pending_wake('trial', 1))
            self.assertEqual(PullScheduler(store).snapshot(result['updated_at']).tickets, ())
        finally:
            store.close()
        code, data = self.cli(['status', *self.selection, '--recovery'])
        self.assertEqual((code, data['thread_id'], data['terminal_turn_id']), (0, 'test-thread', 'test-turn'))
        self.assertEqual(data['request'], self.request.read_text())
        self.assertTrue(data['checkpoint_verified'])
        Path(data['verified_draft']).write_text('tampered')
        self.assertEqual(self.cli(['status', *self.selection, '--recovery']), (1, None))

    def test_default_effort_preserves_unset_wire_field(self):
        self.start[self.start.index('--effort') + 1] = 'default'
        result = self.run_case('completed')[1]
        self.assertEqual((result['state'], result['execution']['effective_settings']['reasoningEffort']),
                         ('completed', None))
        params, = [params for method, params in self.server.methods if method == 'turn/start']
        self.assertNotIn('effort', params)
        profile = (self.server.trial.root / 'codex-home' / 'config.toml').read_text()
        self.assertNotIn('model_reasoning_effort', profile)

    def test_foreground_turn_count_uses_exact_request_expiry_and_owner(self):
        self.run_case('completed')
        with closing(OfflineTaskStore(self.database)) as store:
            task = store.get('trial', 1)
            active = replace(task, state=State.RUNNING, contract=replace(task.contract, max_attempts=2))
            root = Path(runtime.request_record(store, active)['session_root'])
            expiry = active.contract.expires_at
            with patch.object(runtime, 'timestamp', return_value=expiry - 1):
                with runtime.owner(self.database):
                    self.assertEqual(runtime.operator_status(store, active, database=self.database)
                                     ['foreground_turns_remaining'], 0)
                with runtime.owner(root) as free:
                    self.assertTrue(free)
                    self.assertEqual(runtime.operator_status(store, active, database=self.database)
                                     ['foreground_turns_remaining'], 1)
                    for state in (State.REGISTERED, State.DRAINING, State.WAITING, State.BLOCKED,
                                  State.COMPLETED, State.CANCELED, State.FAILED):
                        with self.subTest(state=state):
                            self.assertEqual(runtime.operator_status(store, replace(active, state=state),
                                                                     database=self.database)
                                             ['foreground_turns_remaining'], 0)
            with runtime.owner(root), patch.object(runtime, 'timestamp', return_value=expiry):
                self.assertEqual(runtime.operator_status(store, active, database=self.database)
                                 ['foreground_turns_remaining'], 0)

    def test_denial_before_any_tool_still_parks_a_clean_checkpoint(self):
        self.assertEqual(self.run_case('limit-no-draft')[1]['state'], 'waiting')
        code, data = self.cli(['status', *self.selection, '--recovery'])
        self.assertEqual((code, data['checkpoint_verified'], data['verified_draft']), (0, True, None))

    def test_generic_error_never_creates_quota_checkpoint(self):
        result = self.run_case('other-error')[1]
        self.assertEqual((result['state'], result['checkpoint_present']), ('blocked', False))

    def test_timeout_leaves_uncertain_state_and_never_retries(self):
        result = self.run_case('timeout')[1]
        self.assertEqual((result['state'], result['failure']), ('blocked', 'experimental-time-budget'))
        self.assertEqual([method for method, _ in self.server.methods].count('turn/start'), 1)
        code, status = self.cli(['cancel', *self.selection, '--revision', str(result['revision']), '--confirm'])
        self.assertEqual((code, status['state']), (0, 'blocked'))

    def test_cancel_uses_exact_turn_and_requires_terminal_stop(self):
        self.assertEqual(self.run_case('operator-cancel')[1]['state'], 'canceled')
        self.assertEqual([params for method, params in self.server.methods if method == 'turn/interrupt'],
                         [{'threadId': 'test-thread', 'turnId': 'test-turn'}])
        self.assertFalse((self.workspace / 'recovery.md').exists())

    def test_pending_tool_prevents_checkpoint(self):
        result = self.run_case('unsettled')[1]
        self.assertEqual((result['state'], result['checkpoint_present']), ('blocked', False))

    def test_unfinished_native_retry_prevents_checkpoint(self):
        result = self.run_case('retry')[1]
        self.assertEqual((result['state'], result['checkpoint_present']), ('blocked', False))

    def test_unexpected_effect_blocks(self):
        result = self.run_case('foreign-effect')[1]
        self.assertEqual((result['state'], result['failure']), ('blocked', 'unexpected-native-effect'))
        self.assertFalse((self.workspace / 'recovery.md').exists())

    def test_independent_completion_criterion_blocks_publication(self):
        result = self.run_case('invalid-completion')[1]
        self.assertEqual((result['state'], result['failure']), ('blocked', 'required-content-missing'))
        self.assertFalse((self.workspace / 'recovery.md').exists())

    def test_native_configuration_drift_blocks_publication(self):
        result = self.run_case('profile-drift')[1]
        self.assertEqual(result['state'], 'blocked')
        self.assertFalse((self.workspace / 'recovery.md').exists())

    def test_existing_target_rejected_before_native_access(self):
        (self.workspace / 'recovery.md').write_text('existing')
        with patch.object(runtime, 'native_environment') as native:
            self.assertEqual(self.cli(self.start), (1, None))
            native.assert_not_called()
