from hashlib import sha256
import json
from dataclasses import replace
from pathlib import Path
import signal
import shlex
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from continuum.drain import BoundaryEvent, DrainEpisode, Effect, Operation, Signal
from continuum.handoff import NATIVE_SIGNAL
from continuum.lease import LeaseCoordinator
from continuum.lifecycle import ContractError, ExecutionBinding, RequestContract, State
from continuum.portability import fingerprint
from continuum.scheduler import PullScheduler
from continuum.systemd_wake import ClockStamp
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore
from experiments.live.controller_restart import (
    FixtureAppServer, FixtureCanaryGrant, FixtureResumeConsent, capture_pause, config_fingerprint, finish_fixture, recover_once,
    workspace_fingerprint,
)
from experiments.live.execution_control_trial import ORIGINAL, encoded

PROJECT = Path(__file__).resolve().parents[1]
SESSION = 'owned-thread'
KEY = ('fixture-task', 1)


def user_message(text):
    return {'type': 'userMessage', 'content': [{'type': 'text', 'text': text}]}


def persist_pause(database, workspace, transcript, at):
    from contextlib import closing
    with closing(OfflineTaskStore(database, existing_only=True)) as store:
        ctl = SimulationController(store)
        task = ctl.drain(FakeProvider('fake:codex'), store.get(*KEY), at).task
        episode = DrainEpisode(task, at=at, deadline=at+8, operations=(Operation('write', Effect.MUTATION),),
                               inventory_complete=True, inventory_receipt='fixture-inventory')
        episode.accept(BoundaryEvent(episode.fence, 1, at+1, Signal.SETTLED, 'tool-ended', 'write'), now=at+1)
        episode.accept(BoundaryEvent(episode.fence, 2, at+2, Signal.QUIESCENT, 'source-idle'), now=at+2)
        return capture_pause(store, task, episode, (transcript/'read.json').read_bytes(),
                             workspace, ('a.txt',), at+3, due_at=at+10)


class ControllerRestartTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.profile = self.root / 'profile'
        self.profile.mkdir()
        (self.profile / 'config.toml').write_text('sandbox_mode = "read-only"\n')
        (self.profile / 'environments.toml').write_text('include_local = false\n')
        self.transcript = self.root / 'transcript'
        self.transcript.mkdir()
        self.database = self.root / 'tasks.db'
        self.git('init', '-q', '-b', 'main')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                 'commit', '--allow-empty', '-qm', 'base')
        self.response = {
            'model': 'fixture-model', 'modelProvider': 'openai', 'reasoningEffort': None,
            'serviceTier': None, 'cwd': str(self.workspace), 'runtimeWorkspaceRoots': [],
            'approvalPolicy': 'never', 'approvalsReviewer': 'user',
            'sandbox': {'type': 'readOnly', 'networkAccess': False},
            'activePermissionProfile': None, 'instructionSources': [],
        }
        self.request = RequestContract(
            *KEY, 'original', 'fixture-scope', ('files-exact', 'final-reply'), 200, 4, True,
            sha256(ORIGINAL.encode()).hexdigest(), 'b' * 64, workspace_fingerprint(self.workspace),
            'approval', ('read', 'write'), ('code',),
        )
        self.binding = ExecutionBinding(
            'fake:codex', 'fixture-account', SESSION, self.request.workspace_id,
            config_fingerprint(self.response, self.workspace, self.profile), 'fixture-authority',
            'fixture-binding', 1, 'approval', ('read', 'write'), ('code',),
        )
        with self.store_context() as store:
            ctl = SimulationController(store)
            provider = FakeProvider('fake:codex')
            ctl.start(provider, ctl.activate(provider, self.request, self.binding, 0,
                                             explicit_opt_in=True), 1)

    def git(self, *args):
        subprocess.run(['git', '-C', str(self.workspace), *args], check=True, capture_output=True)

    def store_context(self):
        from contextlib import closing
        return closing(OfflineTaskStore(self.database))

    def current(self):
        with self.store_context() as store:
            return store.get(*KEY)

    def replies(self, pauses, *, model=None, reply=True):
        turns = [{'id': 'paused-1' if n == 1 else f'continue-{n-1}', 'status': 'interrupted',
                  'items': [user_message(ORIGINAL if n == 1 else 'Continue')]}
                 for n in range(1, pauses + 1)]
        thread = {'id': SESSION, 'ephemeral': False, 'status': {'type': 'idle'}, 'turns': turns}
        (self.transcript / 'read.json').write_bytes(encoded({'id': 1, 'result': {'thread': thread}}))
        resumed = self.response if model is None else dict(self.response, model=model)
        (self.transcript / 'resume.json').write_bytes(encoded({'id': 2, 'result': {
            'thread': thread, **resumed,
        }}))
        if reply:
            (self.transcript / 'start.json').write_bytes(encoded({'id': 3, 'result': {
                'turn': {'id': f'continue-{pauses}', 'status': 'inProgress'},
            }}))

    def pause(self, n=1, *, at=10):
        self.replies(n)
        if n == 1:
            with (self.workspace / 'a.txt').open('xb') as artifact:
                artifact.write(b'A\n')
        return persist_pause(self.database, self.workspace, self.transcript, at)

    def run_process(self, now, *, prelude=''):
        args = [str(self.database), str(self.workspace), str(self.profile), str(self.transcript),
                *map(str, KEY), str(now)]
        cmd = ([sys.executable, '-m', 'experiments.live.controller_restart', *args] if not prelude
               else [sys.executable, '-c', prelude, *args])
        return subprocess.Popen(cmd, cwd=PROJECT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def collect(self, child, *, code=0):
        try:
            output, error = child.communicate(timeout=20)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=5)
        self.assertEqual(child.returncode, code, error.decode())
        return json.loads(output) if output else None

    def commands(self):
        commands = sorted(self.transcript.glob('sent-*.json'))
        return [json.loads(path.read_bytes()) for path in commands]

    def test_new_process_reconstructs_and_completes_after_two_pauses(self):
        first = self.pause()
        self.assertEqual(self.collect(self.run_process(20))['state'], 'running')
        second = self.pause(2, at=30)
        self.assertNotEqual(first.checkpoint_digest, second.checkpoint_digest)
        self.assertEqual(self.collect(self.run_process(40))['state'], 'running')
        self.assertEqual(len(self.commands()), 2)
        self.assertTrue(all(row['params']['threadId'] == SESSION for row in self.commands()))
        (self.workspace / 'b.txt').write_bytes(b'B\n')
        with self.store_context() as store:
            task = store.get(*KEY)
            thread = json.loads((self.transcript / 'read.json').read_text())['result']['thread']
            thread['turns'].append({'id': 'continue-2', 'status': 'completed', 'items': [
                user_message(NATIVE_SIGNAL), {'type': 'agentMessage', 'text': 'DONE'},
            ]})
            done = finish_fixture(store, task, self.workspace, now=50,
                                  read_reply=encoded({'id': 1, 'result': {'thread': thread}}),
                                  start_reply=(self.transcript / 'start.json').read_bytes())
            self.assertEqual((done.state, done.contract, done.binding), (State.COMPLETED, self.request, self.binding))
            self.assertFalse(PullScheduler(store).snapshot(50).tickets)
            self.assertIsNone(LeaseCoordinator(store).current(*KEY))

    def test_controller_killed_after_checkpoint_reconstructs_from_disk(self):
        self.replies(1)
        (self.workspace / 'a.txt').write_bytes(b'A\\n')
        code = '''
import os, signal, sys
from pathlib import Path
sys.path.insert(0, 'tests')
from test_controller_restart import persist_pause
persist_pause(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[4]), 10)
os.kill(os.getpid(), signal.SIGKILL)
'''
        self.collect(self.run_process(20, prelude=code), code=-signal.SIGKILL)
        self.assertEqual(self.collect(self.run_process(20))['state'], 'running')
        self.assertEqual(len(self.commands()), 1)

    def test_competing_processes_and_stale_ticket_emit_one_command(self):
        first = self.pause()
        with self.store_context() as store:
            ticket = PullScheduler(store).snapshot(20).due[0]
        hold = '''
import sys, time
from experiments.live.controller_restart import FixtureAppServer, main
dispatch = FixtureAppServer.dispatch
def wait_with_lease(self, request, lease):
    (self.directory/'claimed').touch()
    deadline = time.monotonic() + 10
    while not (self.directory/'proceed').exists():
        if time.monotonic() >= deadline:
            raise TimeoutError('fixture race barrier')
        time.sleep(.01)
    return dispatch(self, request, lease)
FixtureAppServer.dispatch = wait_with_lease
sys.exit(main())
'''
        first_worker = self.run_process(20, prelude=hold)
        try:
            deadline = monotonic() + 10
            while not (self.transcript/'claimed').exists():
                self.assertIsNone(first_worker.poll())
                self.assertLess(monotonic(), deadline)
                sleep(.01)
            self.assertEqual(self.collect(self.run_process(20))['reason'], 'controller-already-active')
            (self.transcript/'proceed').touch()
            self.assertEqual(self.collect(first_worker)['state'], 'running')
        finally:
            if first_worker.poll() is None:
                first_worker.kill()
                first_worker.communicate(timeout=5)
        result = recover_once(self.database, *KEY, 20, self.workspace, self.profile,
                              FixtureAppServer(self.transcript), expected_ticket=ticket)
        self.assertEqual(result.reason, 'stale-wake')
        self.assertGreater(self.current().revision, first.revision)
        self.assertEqual(self.current().state, State.RUNNING)
        self.assertEqual(len(self.commands()), 1)

    def test_lost_turn_reply_blocks_without_retry(self):
        self.pause()
        (self.transcript / 'start.json').unlink()
        self.assertEqual(self.collect(self.run_process(20))['state'], 'blocked')
        self.assertEqual(self.collect(self.run_process(21))['state'], 'blocked')
        self.assertEqual(len(self.commands()), 1)

    def test_controller_killed_after_issue_does_not_resend(self):
        self.pause()
        code = '''
import os, signal
from experiments.live.controller_restart import FixtureAppServer, main
def crash(self, request, lease):
    os.kill(os.getpid(), signal.SIGKILL)
FixtureAppServer.dispatch = crash
main()
'''
        self.collect(self.run_process(20, prelude=code), code=-signal.SIGKILL)
        self.assertEqual(self.current().state, State.RESUMING)
        self.assertFalse(self.commands())
        self.assertEqual(self.collect(self.run_process(21))['state'], 'blocked')
        self.assertFalse(self.commands())

    def test_workspace_and_execution_binding_drift_block(self):
        self.pause()
        self.replies(1, model='changed')
        self.assertEqual(self.collect(self.run_process(20))['reason'], 'configuration-binding-mismatch')
        self.assertFalse(self.commands())

    def test_active_native_thread_is_fenced(self):
        self.pause()
        path = self.transcript / 'resume.json'
        reply = json.loads(path.read_bytes())
        reply['result']['thread']['status'] = {'type': 'active'}
        path.write_bytes(encoded(reply))
        self.assertEqual(self.collect(self.run_process(20))['reason'], 'thread identity or state unverified')
        self.assertFalse(self.commands())

    def test_profile_hash_drift_blocks_dispatch(self):
        self.pause()
        (self.profile / 'environments.toml').write_text('include_local = false\n# altered after pause\n')
        self.assertEqual(self.collect(self.run_process(20))['reason'], 'configuration-binding-mismatch')
        self.assertFalse(self.commands())

    def test_model_completion_text_cannot_substitute_for_file_oracle(self):
        self.pause()
        self.assertEqual(self.collect(self.run_process(20))['state'], 'running')
        thread = json.loads((self.transcript/'read.json').read_text())['result']['thread']
        thread['turns'].append({'id': 'continue-1', 'status': 'completed', 'items': [
            user_message(NATIVE_SIGNAL), {'type': 'agentMessage', 'text': 'DONE'},
        ]})
        (self.workspace/'b.txt').write_bytes(b'wrong bytes')
        with self.store_context() as store, self.assertRaisesRegex(ContractError, 'artifact-oracle'):
            finish_fixture(store, store.get(*KEY), self.workspace, now=21,
                           read_reply=encoded({'id': 1, 'result': {'thread': thread}}),
                           start_reply=(self.transcript/'start.json').read_bytes())
        self.assertEqual(self.current().state, State.RUNNING)

    def test_changed_workspace_blocks_dispatch(self):
        self.pause()
        (self.workspace/'a.txt').write_bytes(b'changed\n')
        self.assertEqual(self.collect(self.run_process(20))['state'], 'blocked')
        self.assertFalse(self.commands())

    def test_native_pause_from_unrelated_second_turn_is_rejected(self):
        self.pause()
        self.assertEqual(self.collect(self.run_process(20))['state'], 'running')
        self.replies(2)
        path = self.transcript / 'read.json'
        read = json.loads(path.read_bytes())
        read['result']['thread']['turns'][-1]['id'] = 'foreign-turn'
        path.write_bytes(encoded(read))
        with self.assertRaisesRegex(ContractError, 'fixture-paused-turn-lacks-launch-receipt'):
            persist_pause(self.database, self.workspace, self.transcript, 30)
        self.assertEqual(len(self.commands()), 1)

    def test_controller_killed_after_dispatch_never_resends(self):
        self.pause()
        code = '''
import os, signal, sys
from experiments.live.controller_restart import FixtureAppServer, main
dispatch = FixtureAppServer.dispatch
def crash(self, request, lease):
    dispatch(self, request, lease)
    os.kill(os.getpid(), signal.SIGKILL)
FixtureAppServer.dispatch = crash
sys.exit(main())
'''
        self.collect(self.run_process(20, prelude=code), code=-signal.SIGKILL)
        self.assertEqual(self.current().state, State.RESUMING)
        self.assertEqual(len(self.commands()), 1)
        self.assertEqual(self.collect(self.run_process(21))['state'], 'blocked')
        self.assertEqual(len(self.commands()), 1)

    def test_missing_or_tampered_checkpoint_never_dispatches(self):
        paused = self.pause()
        with sqlite3.connect(self.database) as db:
            original = db.execute('SELECT payload FROM checkpoints WHERE id=?',
                                  (paused.checkpoint_ref,)).fetchone()[0]
            db.execute('UPDATE checkpoints SET payload=? WHERE id=?', ('{}', paused.checkpoint_ref))
        self.collect(self.run_process(20), code=2)
        with sqlite3.connect(self.database) as db:
            db.execute('UPDATE checkpoints SET payload=? WHERE id=?', (original, paused.checkpoint_ref))
            db.execute('DELETE FROM checkpoints WHERE id=?', (paused.checkpoint_ref,))
        self.collect(self.run_process(20), code=2)
        self.assertFalse(self.commands())

    def reactive_pause(self, *, retry=False, settled=True, due=20, canary_only=False):
        self.replies(1)
        read = json.loads((self.transcript / 'read.json').read_bytes())
        resumed = json.loads((self.transcript / 'resume.json').read_bytes())
        thread = read['result']['thread']
        turn = thread['turns'][0]
        error = {'codexErrorInfo': 'usageLimitExceeded', 'message': 'fixture limit'}
        item = {'id': 'write-a', 'type': 'fileChange', 'status': 'completed', 'changes': [{'path': 'a.txt'}]}
        turn.update(status='failed', error=error)
        turn['items'].append(item)
        resumed['result']['thread'] = thread
        (self.transcript / 'read.json').write_bytes(encoded(read))
        (self.transcript / 'resume.json').write_bytes(encoded(resumed))
        (self.workspace / 'a.txt').write_bytes(b'A\n')
        scope = {'threadId': SESSION, 'turnId': turn['id']}
        events = [{'method': 'item/started', 'params': {**scope, 'item': dict(item, status='inProgress')}}]
        if settled:
            events.append({'method': 'item/completed', 'params': {**scope, 'item': item}})
        events.extend([
            {'method': 'error', 'params': {**scope, 'error': error, 'willRetry': retry}},
            {'method': 'turn/completed', 'params': {'threadId': SESSION, 'turn': dict(turn, items=[])}},
        ])
        with self.store_context() as store:
            ctl = SimulationController(store)
            provider = FakeProvider('fake:codex')
            draining = ctl.drain(provider, store.get(*KEY), 10).task
            episode = DrainEpisode(draining, at=10, deadline=18, operations=(Operation('write-a', Effect.MUTATION),),
                                   inventory_complete=True, inventory_receipt='fixture-inventory')
            episode.accept(BoundaryEvent(episode.fence, 1, 11, Signal.SETTLED, 'tool-ended', 'write-a'), now=11)
            episode.accept(BoundaryEvent(episode.fence, 2, 12, Signal.QUIESCENT, 'source-idle'), now=12)
            initial_quota = self.quota_reply(allowed=False, short=100, reset_at=20)
            return capture_pause(store, draining, episode, encoded(read), self.workspace, ('a.txt',), 13,
                                 due_at=due, limit_notifications=encoded(events), limit_quota=initial_quota,
                                 canary_only=canary_only)

    def quota_reply(self, *, allowed, short, reset_at):
        meter = {'limitId': 'fixture-meter', 'primary': {'windowDurationMins': 300, 'usedPercent': short,
                 'resetsAt': reset_at}, 'secondary': {'windowDurationMins': 10080, 'usedPercent': 55, 'resetsAt': 150}}
        return encoded({'id': 5, 'result': {
            'accountId': self.binding.account_ref, 'ordinaryUsageAllowed': allowed,
            'rateLimits': meter, 'rateLimitsByLimitId': {'fixture-meter': meter},
        }})

    def reactive_quota(self, *, allowed=True):
        (self.transcript / 'quota.json').write_bytes(self.quota_reply(allowed=allowed, short=45, reset_at=100))

    def reactive_process(self, token, *, now=20):
        prelude = """
import json, sys
from pathlib import Path
from continuum.systemd_wake import ClockStamp
from experiments.live.controller_restart import FixtureAppServer, recover_once
db, workspace, profile, transcript, task, generation, now = sys.argv[1:]
now = int(now)
stamp = lambda seconds: ClockStamp('a'*32, seconds*10**9, seconds*10**9)
result = recover_once(Path(db), task, int(generation), now, Path(workspace), Path(profile),
                      FixtureAppServer(Path(transcript)), scheduled=(TOKEN, stamp(13), stamp(now)))
print(json.dumps({'state': result.task.state.value, 'reason': result.reason}))
"""
        return self.collect(self.run_process(now, prelude=prelude.replace('TOKEN', repr(token))))

    def reactive_timer(self):
        from continuum.systemd_wake import ClockStamp, SystemdWake, unit_id
        stamp = ClockStamp('a' * 32, 13 * 10**9, 13 * 10**9)
        with self.store_context() as store:
            timer = SystemdWake(store)
            ticket, = timer.scheduler.snapshot(13).future
            units = timer.units(stamp, self.database, Path(sys.executable), PROJECT)
            self.assertIn('OnCalendar=1970-01-01 00:00:20 UTC', units[1].content)
            exec_start = next(line for line in units[0].content.splitlines() if line.startswith('ExecStart='))
            args = shlex.split(exec_start.split('=', 1)[1])
            self.assertEqual(args[5:7], ['callback', unit_id(ticket)])
            return args[6]

    def test_reactive_limit_timer_restarts_exact_thread_and_finishes(self):
        self.reactive_pause()
        self.reactive_quota()
        token = self.reactive_timer()
        self.assertEqual(self.reactive_process(token, now=19)['reason'], 'wake-unavailable')
        self.assertEqual(self.reactive_process(token)['state'], 'running')
        self.assertEqual(self.reactive_process(token)['reason'], 'wake-unavailable')
        self.assertEqual([r['params']['threadId'] for r in self.commands()], [SESSION])
        (self.workspace / 'b.txt').write_bytes(b'B\n')
        thread = json.loads((self.transcript / 'read.json').read_bytes())['result']['thread']
        thread['turns'].append({'id': 'continue-1', 'status': 'completed',
                                'items': [user_message(NATIVE_SIGNAL), {'type': 'agentMessage', 'text': 'DONE'}]})
        with self.store_context() as store:
            finished = finish_fixture(store, store.get(*KEY), self.workspace, now=21,
                                      read_reply=encoded({'id': 1, 'result': {'thread': thread}}),
                                      start_reply=(self.transcript / 'start.json').read_bytes())
            self.assertEqual((finished.state, finished.contract, finished.binding),
                             (State.COMPLETED, self.request, self.binding))
            self.assertIsNone(store.pending_wake(*KEY))
            self.assertIsNone(LeaseCoordinator(store).current(*KEY))

    def test_reactive_denial_blocks_dispatch(self):
        self.reactive_pause()
        self.reactive_quota(allowed=False)
        result = self.reactive_process(self.reactive_timer())
        self.assertEqual(result, {'state': 'blocked', 'reason': 'reactive-fixture-quota-denied-or-unverified'})
        self.assertEqual(self.commands(), [])

    def test_reactive_pending_retry_blocks_checkpoint(self):
        with self.assertRaisesRegex(ContractError, 'terminal limit event mismatch'):
            self.reactive_pause(retry=True)
        self.assertIsNone(self.current().checkpoint_ref)

    def test_reactive_unsettled_item_blocks_checkpoint(self):
        with self.assertRaisesRegex(ContractError, 'unsettled persisted limit effects'):
            self.reactive_pause(settled=False)
        self.assertIsNone(self.current().checkpoint_ref)

    def test_reactive_lost_launch_receipt_is_never_resent(self):
        self.reactive_pause()
        self.reactive_quota()
        token = self.reactive_timer()
        (self.transcript / 'start.json').unlink()
        self.assertEqual(self.reactive_process(token)['state'], 'blocked')
        self.assertEqual(self.reactive_process(token)['state'], 'blocked')
        self.assertEqual(len(self.commands()), 1)

    def test_reactive_timer_cannot_precede_bound_reset_hint(self):
        with self.assertRaisesRegex(ContractError, 'mismatches-reset-hint'):
            self.reactive_pause(due=19)
        self.assertIsNone(self.current().checkpoint_ref)

    def canary_grant(self):
        self.reactive_pause(canary_only=True)
        return FixtureCanaryGrant(self.reactive_timer(), fingerprint(self.binding), 'paused-1', 20, 125, True)

    def canary_receipt(self, *, at=21, allowed=None, short=40, account=None):
        reply = json.loads(self.quota_reply(allowed=allowed, short=short, reset_at=110))
        if account is not None:
            reply['result']['accountId'] = account
        (self.transcript / 'canary-quota.json').write_bytes(encoded(
            {'id': 6, 'result': {'localReceiptAt': at, 'reply': reply}}))

    def canary_run(self, grant, *, now=21):
        projected = ClockStamp('a'*32, 13*10**9, 13*10**9)
        current = ClockStamp('a'*32, now*10**9, now*10**9)
        return recover_once(self.database, *KEY, now, self.workspace, self.profile,
                            FixtureAppServer(self.transcript), scheduled=(grant.wake_id, projected, current),
                            canary=grant)

    def test_canary_exact_denied_turn_resumes_once_and_completes_original_request(self):
        grant = self.canary_grant()
        self.canary_receipt()
        before = (self.workspace / 'a.txt').stat()
        result = self.canary_run(grant)
        self.assertEqual(result.task.state, State.RUNNING)
        self.assertEqual(self.canary_run(grant).reason, 'wake-unavailable')
        self.assertEqual([command['params']['threadId'] for command in self.commands()], [SESSION])
        (self.workspace / 'b.txt').write_bytes(b'B\n')
        thread = json.loads((self.transcript / 'read.json').read_bytes())['result']['thread']
        thread['turns'].append({'id': 'continue-1', 'status': 'completed',
                                'items': [user_message(NATIVE_SIGNAL), {'type': 'agentMessage', 'text': 'DONE'}]})
        with self.store_context() as store:
            finished = finish_fixture(store, store.get(*KEY), self.workspace, now=22,
                                      read_reply=encoded({'id': 1, 'result': {'thread': thread}}),
                                      start_reply=(self.transcript / 'start.json').read_bytes())
            self.assertEqual((finished.state, finished.contract, finished.binding),
                             (State.COMPLETED, self.request, self.binding))
            self.assertIsNone(store.pending_wake(*KEY))
            self.assertIsNone(LeaseCoordinator(store).current(*KEY))
        self.assertEqual((self.workspace / 'a.txt').stat().st_mtime_ns, before.st_mtime_ns)

    def advisory_canary_fixture(self):
        self.database = self.root / 'advisory-tasks.db'
        consent = FixtureResumeConsent(*KEY, self.request.request_digest, self.request.scope_digest,
                                       self.request.workspace_id, self.binding.account_ref,
                                       self.binding.config_fingerprint, 125, 1, True)
        self.request = replace(self.request, authorization_ref=consent.ref)
        self.binding = replace(self.binding, authority_ref=consent.ref)
        with self.store_context() as store:
            controller = SimulationController(store)
            provider = FakeProvider('fake:codex')
            controller.start(provider, controller.activate(provider, self.request, self.binding, 0,
                                                             explicit_opt_in=True), 1)
        parked = self.reactive_pause(canary_only=True)
        grant = FixtureCanaryGrant(self.reactive_timer(), fingerprint(self.binding), 'paused-1', 20, 125, True, consent)
        self.canary_receipt()
        path = self.transcript / 'canary-quota.json'
        packet = json.loads(path.read_bytes())
        packet['result']['advisoryRead'] = {
            'confirmed': True, 'wake': grant.wake_id, 'checkpoint': parked.checkpoint_digest,
            'authGeneration': self.binding.authority_fingerprint, 'approvedAt': 20, 'expiresAt': 25,
            'accountReceipt': {'account': {'type': 'chatgpt'},
                               'workspaceRouting': {'chatgptAccountId': self.binding.account_ref}},
        }
        path.write_bytes(encoded(packet))
        return grant, path, packet

    def test_advisory_canary_binds_initial_consent_and_a_fresh_scheduled_read(self):
        grant, _, _ = self.advisory_canary_fixture()
        result = self.canary_run(grant)
        self.assertEqual(result.task.state, State.RUNNING)
        self.assertEqual([cmd['params']['threadId'] for cmd in self.commands()], [SESSION])
        self.assertEqual(self.canary_run(grant).reason, 'wake-unavailable')
        self.assertEqual(len(self.commands()), 1)

    def test_advisory_canary_refuses_missing_initial_consent(self):
        grant, _, _ = self.advisory_canary_fixture()
        self.assertEqual(self.canary_run(replace(grant, initial_consent=None)).reason,
                         'advisory-canary-initial-consent-required')
        self.assertEqual(self.commands(), [])

    def test_advisory_canary_does_not_promote_a_foreign_account_read(self):
        grant, path, packet = self.advisory_canary_fixture()
        packet['result']['advisoryRead']['accountReceipt']['workspaceRouting']['chatgptAccountId'] = 'other'
        path.write_bytes(encoded(packet))
        self.assertEqual(self.canary_run(grant).reason, 'advisory-canary-account-scope-mismatch')
        self.assertEqual(self.commands(), [])

    def test_canary_expired_grant_blocks(self):
        self.assertEqual(self.canary_run(replace(self.canary_grant(), expires_at=21)).reason,
                         'canary-grant-expired-or-invalid')
        self.assertEqual(self.commands(), [])

    def test_canary_confirmation_required(self):
        self.assertEqual(self.canary_run(replace(self.canary_grant(), confirmed=False)).reason,
                         'canary-grant-not-confirmed')
        self.assertEqual(self.commands(), [])

    def test_canary_grant_not_transferable_to_changed_binding(self):
        self.assertEqual(self.canary_run(replace(self.canary_grant(), binding_digest='0'*64)).reason,
                         'canary-grant-scope-mismatch')
        self.assertEqual(self.commands(), [])

    def test_canary_requires_original_denied_turn(self):
        self.assertEqual(self.canary_run(replace(self.canary_grant(), failed_turn_id='another-turn')).reason,
                         'canary-terminal-turn-mismatch')
        self.assertEqual(self.commands(), [])

    def test_canary_requires_hint_to_have_elapsed(self):
        self.assertEqual(self.canary_run(self.canary_grant(), now=20).reason, 'canary-reset-hint-not-elapsed')
        self.assertEqual(self.commands(), [])

    def test_canary_requires_post_hint_read(self):
        grant = self.canary_grant()
        self.canary_receipt(at=20)
        self.assertEqual(self.canary_run(grant).reason, 'canary-read-not-fresh')
        self.assertEqual(self.commands(), [])

    def test_canary_requires_quota_account_binding(self):
        grant = self.canary_grant()
        self.canary_receipt(account='foreign-account')
        self.assertEqual(self.canary_run(grant).reason, 'canary-quota-account-unverified')
        self.assertEqual(self.commands(), [])

    def test_canary_checks_denial_in_any_window(self):
        grant = self.canary_grant()
        self.canary_receipt(allowed=True, short=100)
        self.assertEqual(self.canary_run(grant).reason, 'canary-quota-denied')
        self.assertEqual(self.commands(), [])

    def test_canary_requires_same_effective_settings(self):
        grant = self.canary_grant()
        reply_file = self.transcript / 'resume.json'
        changed = json.loads(reply_file.read_bytes())
        changed['result']['model'] = 'different-model'
        reply_file.write_bytes(encoded(changed))
        self.assertEqual(self.canary_run(grant).reason, 'configuration-binding-mismatch')
        self.assertEqual(self.commands(), [])

    def test_canary_provider_rejection_consumes_wake(self):
        grant = self.canary_grant()
        self.canary_receipt()
        (self.transcript / 'start.json').write_bytes(encoded({
            'id': 3, 'error': {'code': -32000, 'message': 'fixture limit',
                               'data': {'codexErrorInfo': 'usageLimitExceeded'}},
        }))
        result = self.canary_run(grant)
        self.assertEqual((result.task.state, result.reason), (State.BLOCKED, 'canary-provider-rejected'))
        self.assertEqual(self.canary_run(grant).task.state, State.BLOCKED)
        self.assertEqual(len(self.commands()), 1)

    def test_canary_missing_launch_receipt_consumes_wake(self):
        grant = self.canary_grant()
        self.canary_receipt()
        (self.transcript / 'start.json').unlink()
        result = self.canary_run(grant)
        self.assertEqual((result.task.state, result.reason), (State.BLOCKED, 'canary-receipt-uncertain'))
        self.assertEqual(self.canary_run(grant).task.state, State.BLOCKED)
        self.assertEqual(len(self.commands()), 1)

    def test_canary_checkpoint_cannot_use_ordinary_fixture_admission(self):
        grant = self.canary_grant()
        self.reactive_quota()
        self.assertEqual(self.reactive_process(grant.wake_id, now=21)['reason'],
                         'canary-grant-required-for-this-checkpoint')
        self.assertEqual(self.commands(), [])

    def test_canary_interrupted_preflight_cannot_reclaim_expired_lease(self):
        grant = self.canary_grant()
        with patch.object(FixtureAppServer, 'read_canary_quota', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.canary_run(grant)
        self.canary_receipt(at=52)
        self.assertEqual(self.canary_run(grant, now=52).reason, 'canary-lease-already-claimed')
        self.assertEqual(self.commands(), [])

    def test_reactive_issued_command_reconciles_after_callback_process_loss(self):
        self.reactive_pause()
        self.reactive_quota()
        token = self.reactive_timer()
        schedule = (token, ClockStamp('a'*32, 13*10**9, 13*10**9),
                    ClockStamp('a'*32, 20*10**9, 20*10**9))
        with patch.object(FixtureAppServer, 'dispatch', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                recover_once(self.database, *KEY, 20, self.workspace, self.profile,
                             FixtureAppServer(self.transcript), scheduled=schedule)
        self.assertEqual(self.current().state, State.RESUMING)
        self.assertEqual(self.reactive_process(token)['state'], 'blocked')
        self.assertEqual(self.commands(), [])
        with self.store_context() as store:
            self.assertIsNone(LeaseCoordinator(store).current(*KEY))
