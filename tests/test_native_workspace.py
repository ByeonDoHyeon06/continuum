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
