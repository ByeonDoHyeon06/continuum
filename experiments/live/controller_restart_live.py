"""Single approved Controller/App Server restart trial for Codex CLI 0.172.0."""

import argparse
import asyncio
import ctypes
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep, time

from continuum.capture import capture_workspace, verify_workspace
from continuum.drain import BoundaryEvent, DrainEpisode, Effect, Operation, Signal
from continuum.lease import LaunchReceipt, LeaseCoordinator
from continuum.lifecycle import (
    Action, ContractError, Event, ExecutionBinding, RequestContract, State,
    RESTART_TRIAL_AUTHORIZATIONS, RESTART_TRIAL_PROVIDER, RESTART_TRIAL_TASK, is_restart_trial,
)
from continuum.portability import CriterionEvidence, fingerprint
from continuum.reconciliation import HostObservation, HostState, history_digest
from continuum.scheduler import PullScheduler
from continuum.store import OfflineTaskStore
from experiments.live.controller_restart import CRITERIA, workspace_fingerprint
from experiments.live.execution_control_trial import (
    CONTINUE, ORIGINAL, TOOL, Trial, TrialError, digest, durable_new, encoded, launch_config,
    require, running_server, server_command, settings, start_turn, test_profile_hashes,
    verify_history, verify_initial_scope, verify_profile_unchanged, verify_test_config,
)

KEY = (RESTART_TRIAL_TASK, 1)
SCOPE = ('read', 'write')
DATA = ('code',)
SINGLE = (ORIGINAL, CONTINUE)
REPEATED = (
    'Call fixture_step with A, barrier, B, barrier, then C in that order. The controller '
    'will interrupt at each read-only barrier. Continue from the first unfinished step '
    'after each interruption. Each of A, B and C must commit exactly once. After C '
    'reply DONE. Do not use other tools.',
    CONTINUE, CONTINUE,
)
TRIALS = {'graceful': SINGLE, 'crash': SINGLE, 'repeat': REPEATED}
STEPS = ('A', 'B', 'C')
CODEX_VERSION = 'codex-cli 0.172.0'
MODULE = 'experiments.live.controller_restart_live'


def now():
    return int(time())


def event(task, action, at, **fields):
    return Event(*KEY, task.revision, task.attempt, action, at, task.binding.binding_id,
                 task.ownership_epoch, binding=task.binding, **fields)


def tool_definition(steps):
    return {**TOOL, 'inputSchema': {**TOOL['inputSchema'],
            'properties': {'step': {'enum': [*steps, 'barrier']}}}}


def request_fingerprints(requests):
    tool = tool_definition(STEPS[:len(requests)])
    return digest(requests[0].encode()), digest(encoded([SCOPE, DATA, tool, requests[1:], CRITERIA]))


def register_trial(store, workspace, session, config, authority, at, expiry, *, requests=SINGLE):
    workspace_id = workspace_fingerprint(workspace)
    request_digest, scope_digest = request_fingerprints(requests)
    authorization = RESTART_TRIAL_AUTHORIZATIONS[len(requests)]
    contract = RequestContract(*KEY, 'fixture-request', 'fixture-tool-scope', CRITERIA, expiry,
                               len(requests), True, request_digest, scope_digest, workspace_id, authorization,
                               SCOPE, DATA)
    binding = ExecutionBinding(RESTART_TRIAL_PROVIDER, 'existing-chatgpt', session, workspace_id,
                               config, authority, 'isolated-restart-controller', 1,
                               authorization, SCOPE, DATA)
    return store.register(contract, binding, at)


def verified_pause(store, task, workspace, *, at, stopped_at, history_ref, operation_digest, terminal_digest,
                   steps=STEPS[:2]):
    require(0 < task.attempt < len(steps), 'checkpoint-at-invalid-stage')
    committed = steps[:task.attempt]
    operation = Operation('write-' + committed[-1], Effect.MUTATION)
    drain = DrainEpisode(task, at=at, deadline=task.contract.expires_at, operations=(operation,),
                         inventory_complete=True, inventory_receipt='fixture-tool-inventory', restart_trial=True)
    drain.accept(BoundaryEvent(drain.fence, 1, stopped_at, Signal.SETTLED, operation_digest,
                               operation.operation_id), now=stopped_at)
    drain.accept(BoundaryEvent(drain.fence, 2, stopped_at, Signal.QUIESCENT, terminal_digest), now=stopped_at)
    return drain.capture_trial(store, task, stopped_at, root=workspace, allowed_paths=tuple(f'{step.lower()}.txt' for step in committed),
                               due_at=stopped_at, native_history_ref=history_ref,
                               progress_ref='settled-' + committed[-1] + ':' + operation_digest,
                               next_action_ref='fixture-' + steps[task.attempt],
                               criteria=tuple(CriterionEvidence(c, 'unknown') for c in CRITERIA),
                               data_classes=DATA, explicitly_authorized=True)


def native_history_ref(thread):
    turns = [{key: turn[key] for key in ('id', 'status', 'items')} for turn in thread['turns']]
    return 'codex-history:' + digest(encoded([thread['id'], turns]))


def authority_ref(auth):
    info = auth.stat()
    return digest(encoded([info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]))


class RestartTrial(Trial):
    def __init__(self, root, grant, existing):
        super().__init__(root, existing=existing)
        self.started_at = grant['started']
        self.deadline = grant['deadline']
        self.expiry = grant['expiry']
        self.variant = grant['variant']
        self.requests = TRIALS[self.variant]
        self.steps = STEPS[:len(self.requests)]
        self.dispatch_lease = None
        self.launch_confirmed = False

    def artifact_names(self):
        git = self.workspace / '.git'
        require(git.is_dir() and not git.is_symlink(), 'git-workspace-unavailable')
        return super().artifact_names() - {'.git'}

    def reserve_continuation(self):
        coordinator, issued_lease = self.dispatch_lease
        require(coordinator.current(*KEY) == issued_lease and issued_lease.command_digest is not None
                and now() < issued_lease.expires_at, 'issued-lease-unavailable')

    def tool(self, params, request_id):
        if self.turn_number > 1:
            require(self.launch_confirmed, 'fixture-call-before-launch-reconciled')
        return super().tool(params, request_id)

    def settled_receipts(self, steps):
        files = self.verify_artifacts(steps)
        receipts = [digest((self.journal / f'{kind}-{step}').read_bytes())
                    for step in steps for kind in ('intent', 'receipt')]
        return digest(encoded([files, *receipts]))


def assert_manifest_prefix(trial, capture, steps):
    manifest = capture_workspace(trial.workspace, tuple(f'{step.lower()}.txt' for step in steps),
                                 explicitly_authorized=True)
    earlier = replace(manifest, artifacts=manifest.artifacts[:len(capture.manifest.artifacts)])
    require(earlier == capture.manifest, 'earlier-artifact-manifest-changed')


async def commit_pause(rpc, store, task, ids, *, prior_capture=None):
    trial = rpc.trial
    require(trial.terminal == 'interrupted' and rpc.interrupt_id is not None
            and trial.start_reply == ids[-1] and not trial.pending_items, 'safe-stop-not-observed')
    await rpc.result(rpc.interrupt_id, 8)
    await rpc.until(lambda: trial.barrier_resolved, 8)
    read = await rpc.ask('thread/read', {'threadId': trial.thread_id, 'includeTurns': True})
    thread = read['thread']
    verify_history(thread, trial, ids)
    trial.report['interrupt_to_verified_idle_seconds'] = monotonic() - trial.interrupt_at
    await rpc.quiet()
    at = now()
    task = store.apply(event(task, Action.DRAIN, at))
    captured = monotonic()
    history = native_history_ref(thread)
    committed = trial.steps[:len(ids)]
    if prior_capture is not None:
        prior = dict(thread, turns=thread['turns'][:-1])
        require(native_history_ref(prior) == prior_capture.native_history_ref, 'earlier-history-changed-at-pause')
        assert_manifest_prefix(trial, prior_capture, committed)
    task = verified_pause(store, task, trial.workspace, at=at, stopped_at=now(), history_ref=history,
                          operation_digest=trial.settled_receipts(committed),
                          terminal_digest=digest(encoded([ids[-1], trial.terminal, history])), steps=trial.steps)
    store.capture_evidence(*KEY)
    require(task.state == State.WAITING and store.pending_wake(*KEY) is not None, 'checkpoint-not-durable')
    trial.record('checkpoint-committed')
    trial.report.update(checkpoint_verified_at_capture=True, pending_effects_at_pause=0,
                        checkpoint_save_seconds=monotonic() - captured,
                        interrupt_to_checkpoint_seconds=monotonic() - trial.interrupt_at)
    return task


async def pause(root, trial, store, binary, auth):
    command, env, config = launch_config(binary, root, auth)
    profile = test_profile_hashes(config.parent)
    async with running_server(command, env, trial, separate_group=False) as rpc:
        await verify_test_config(rpc)
        response = await rpc.ask('thread/start', {
            'cwd': str(trial.workspace), 'ephemeral': False, 'environments': [],
            'allowProviderModelFallback': False, 'sandbox': 'read-only', 'approvalPolicy': 'never',
            'dynamicTools': [tool_definition(trial.steps)],
        })
        thread = response['thread']
        require(thread['id'] and thread['ephemeral'] is False, 'expected-one-persistent-thread')
        trial.thread_id = thread['id']
        binding = settings(response, profile, trial.workspace)
        verify_initial_scope(binding)
        verify_profile_unchanged(config.parent, profile)
        durable_new(root / 'binding.json', encoded(binding))
        task = register_trial(store, trial.workspace, trial.thread_id, digest(encoded(binding)),
                              authority_ref(auth), now(), trial.expiry, requests=trial.requests)
        task = store.apply(event(task, Action.START, now()))
        trial.report['settings'] = {key: binding[key] for key in (
            'model', 'modelProvider', 'reasoningEffort', 'serviceTier', 'approvalPolicy', 'approvalsReviewer',
        )} | {'permissions': 'read-only', 'network_access_for_native_tools': False}
        first = await start_turn(rpc, trial.requests[0])
        await commit_pause(rpc, store, task, [first])
        if trial.variant == 'crash':
            trial.report['durable_status'] = durable_status(store, failure=False)
            trial.report.update(result='checkpoint-committed-before-kill', planned_signal='SIGKILL')
            durable_new(root / 'pause-report.json', encoded(trial.report))
            os.kill(os.getpid(), signal.SIGKILL)
            raise TrialError('controller-kill-did-not-terminate')


def recover_disk(root, trial, store, auth, expected_attempt):
    task = store.get(*KEY)
    require(is_restart_trial(task) and task.state == State.WAITING and task.attempt == expected_attempt,
            'no-checkpointed-task-for-current-resume')
    store.history(*KEY)
    committed = trial.steps[:task.attempt]
    require((task.contract.request_digest, task.contract.scope_digest) == request_fingerprints(trial.requests)
            and task.contract.max_attempts == len(trial.steps)
            and task.contract.criteria == CRITERIA and task.contract.expires_at == trial.expiry,
            'request-or-completion-contract-mismatch')
    require(task.binding.authority_fingerprint == authority_ref(auth), 'native-auth-binding-changed')
    require(task.contract.workspace_id == task.binding.workspace_id == workspace_fingerprint(trial.workspace),
            'workspace-identity-mismatch')
    capture = store.capture_evidence(*KEY)
    verify_workspace(capture, trial.workspace, explicitly_authorized=True)
    require(capture.next_action_ref == 'fixture-' + trial.steps[task.attempt]
            and capture.progress_ref == 'settled-' + committed[-1] + ':' + trial.settled_receipts(committed),
            'original-progress-or-receipts-mismatch')
    saved = json.loads((root / 'binding.json').read_bytes())
    require(digest(encoded(saved)) == task.binding.config_fingerprint, 'durable-config-binding-mismatch')
    return task, capture, saved


def host_observation(task, capture, timestamp, state, payload, *, launch=None):
    return HostObservation(fingerprint(task), fingerprint(task.binding), history_digest(capture),
                           timestamp, state, True, True, digest(encoded(payload)), launch)


async def resume(root, trial, store, binary, auth, expected_attempt):
    recovered = monotonic()
    task, capture, saved = recover_disk(root, trial, store, auth, expected_attempt)
    trial.report['persistent_state_recovery_seconds'] = monotonic() - recovered
    leases = LeaseCoordinator(store, restart_trial=True)
    claimed_at = now()
    due = PullScheduler(store, restart_trial=True).snapshot(claimed_at).due
    require(len(due) == 1 and (due[0].task_id, due[0].generation) == KEY, 'trial-wake-not-unique')
    lease = leases.claim(due[0], claimed_at, ttl=120)
    require(lease is not None, 'exclusive-lease-unavailable')
    trial.thread_id = task.binding.session_id
    trial.report['exclusive_writes'] = list(trial.steps[:task.attempt])
    command, env, config = server_command(binary, root, auth)
    profile = test_profile_hashes(config.parent)
    require(all(saved.get(name) == value for name, value in profile.items()),
            'profile-file-content-changed-before-restart')
    async with running_server(command, env, trial, separate_group=False) as rpc:
        await verify_test_config(rpc)
        read = await rpc.ask('thread/read', {'threadId': trial.thread_id, 'includeTurns': True})
        prior = read['thread']
        require(native_history_ref(prior) == capture.native_history_ref, 'persisted-native-history-mismatch:read')
        ids = [turn['id'] for turn in prior['turns']]
        require(len(ids) == task.attempt and len(set(ids)) == len(ids), 'history-attempt-mismatch')
        verify_history(prior, trial, ids, before_resume=True)
        reopening = monotonic()
        response = await rpc.ask('thread/resume', {'threadId': trial.thread_id})
        trial.report['thread_resume_rpc_seconds'] = monotonic() - reopening
        verify_history(response['thread'], trial, ids)
        require(native_history_ref(response['thread']) == capture.native_history_ref,
                'persisted-native-history-mismatch:resume')
        current = settings(response, profile, trial.workspace)
        if current != saved:
            fields = sorted(name for name in current.keys() | saved.keys() if current.get(name) != saved.get(name)
                            or name not in current or name not in saved)
            trial.report['changed_binding_fields'] = fields
            raise TrialError('execution-binding-drift')
        verify_initial_scope(current)
        verify_profile_unchanged(config.parent, profile)
        trial.report.update(thread_recovery_verified_seconds=monotonic() - reopening,
                            same_thread_and_binding_verified=True,
                            binding_fields_verified=sorted(current),
                            original_request_and_progress_verified=True,
                            checkpoint_verified_after_restart=True)
        trial.turn_number = task.attempt
        trial.turn_ids = {turn: i for i, turn in enumerate(ids, 1)}
        trial.terminal = 'interrupted'
        trial.resume_verified = True

        authorization = monotonic()
        timestamp = now()
        idle = host_observation(task, capture, timestamp, HostState.IDLE, response)
        issued = leases.issue_trial(lease, timestamp, observation=idle, root=trial.workspace)
        require(issued.candidate is not None, issued.reason)
        active = leases.current(*KEY)
        require(active is not None and active.command_digest == fingerprint(issued.candidate)
                and issued.candidate.continuation.session_id == trial.thread_id, 'issued-command-mismatch')
        trial.dispatch_lease = leases, active
        trial.report['lease_and_admission_seconds'] = monotonic() - authorization
        trial.arm_turn()
        started = await rpc.ask('turn/start', {'threadId': trial.thread_id, 'input': [
            {'type': 'text', 'text': trial.requests[task.attempt], 'text_elements': []},
        ]})
        new_turn = started['turn']['id']
        trial.note_start_reply(new_turn)
        await rpc.until(lambda: trial.active_id is not None)
        require(trial.active_id == new_turn and trial.terminal is None, 'launch-not-confirmed-active')
        timestamp = now()
        receipt = LaunchReceipt(active.command_digest, host_observation(
            issued.task, capture, timestamp, HostState.ACTIVE, started,
            launch=digest(encoded([trial.thread_id, new_turn])),
        ))
        launched = leases.resolve(active, timestamp, receipt=receipt, root=trial.workspace, explicitly_authorized=True)
        require(launched.action == Action.LAUNCHED, launched.reason)
        trial.launch_confirmed = True
        trial.report['lease_to_reconciled_launch_seconds'] = monotonic() - authorization
        await rpc.until(lambda: trial.terminal is not None)
        ids.append(new_turn)
        if trial.turn_number < len(trial.steps):
            await commit_pause(rpc, store, launched.task, ids, prior_capture=capture)
            return
        require(trial.terminal == 'completed' and not trial.pending_items, 'continuation-not-settled')
        read = await rpc.ask('thread/read', {'threadId': trial.thread_id, 'includeTurns': True})
        verify_history(read['thread'], trial, ids)
        prior = dict(read['thread'], turns=read['thread']['turns'][:-1])
        require(native_history_ref(prior) == capture.native_history_ref, 'original-history-changed-after-completion')
        await rpc.quiet()
        artifacts = trial.verify_artifacts(trial.steps)
        assert_manifest_prefix(trial, capture, trial.steps)
        require(trial.report['exclusive_writes'] == list(trial.steps)
                and trial.report['duplicate_calls'] == 0, 'fixture-artifact-oracle-mismatch')
        result = store.apply(event(launched.task, Action.COMPLETE, now(),
                                   evidence_ref=digest(encoded([native_history_ref(read['thread']), artifacts])),
                                   verified_criteria=CRITERIA))
        require(result.state == State.COMPLETED, 'durable-completion-not-observed')
        trial.report.update(completion_verified=True, final_artifact_hashes=artifacts,
                            pending_effects_at_completion=0,
                            resume_execution_seconds=monotonic() - authorization)


def durable_status(store, *, failure):
    task = store.get(*KEY)
    leases = LeaseCoordinator(store, restart_trial=True)
    lease = leases.current(*KEY)
    if failure and task.state in (State.REGISTERED, State.RUNNING, State.DRAINING, State.WAITING, State.RESUMING):
        timestamp = max(now(), task.updated_at)
        if task.state == State.RESUMING and lease is not None:
            task = leases.resolve(lease, timestamp).task
        else:
            task = store.apply(event(task, Action.BLOCK, timestamp))
    active_wake = store.db.execute(
        'SELECT 1 FROM wakes WHERE task_id=? AND generation=? AND retired_revision IS NULL', KEY,
    ).fetchone()
    return {
        'state': task.state.value, 'pending_wake': active_wake is not None,
        'pending_lease': leases.current(*KEY) is not None, 'attempts': task.attempt,
    }


def native_binary():
    binary = shutil.which('codex')
    require(binary and shutil.which('unshare'), 'required-binary-unavailable')
    return binary


def native_auth():
    auth = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'auth.json'
    require(auth.is_file() and not auth.is_symlink(), 'existing-native-file-auth-unavailable')
    return auth.resolve()


def worker(root, phase):
    entered = monotonic()
    existing = phase != 'pause'
    expected_attempt = {'resume': 1, 'resume-again': 2}.get(phase)
    grant = json.loads((root / 'grant.json').read_bytes())
    report = {'result': 'failed', 'worker_entered_at': entered, 'turns_submitted': 0}
    try:
        durable_new(root / f'{phase}.reserved', b'one-shot\n')
    except FileExistsError:
        return 1
    try:
        trial = RestartTrial(root, grant, existing)
        report = trial.report | report
        trial.report = report
        trial.remaining()
        binary, auth = native_binary(), native_auth()
        os.environ.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        if not existing:
            for command in (
                ['git', 'init', '-q', '-b', 'main'],
                ['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                 'commit', '--allow-empty', '-qm', 'fixture'],
            ):
                subprocess.run(command, cwd=trial.workspace, check=True, timeout=min(3, trial.remaining()))
        path = root / 'tasks.db'
        with closing(OfflineTaskStore(path, existing_only=existing)) as store:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                report['controller_ready_at'] = monotonic()
                try:
                    if existing:
                        asyncio.run(resume(root, trial, store, binary, auth, expected_attempt))
                    else:
                        asyncio.run(pause(root, trial, store, binary, auth))
                    report['result'] = 'passed'
                finally:
                    try:
                        report['durable_status'] = durable_status(store, failure=report['result'] != 'passed')
                    except ContractError:
                        report['durable_status'] = {'state': 'unknown'}
                    if report.get('completion_verified'):
                        require(report['durable_status'] == {
                            'state': 'completed', 'pending_wake': False, 'pending_lease': False, 'attempts': len(trial.steps),
                        }, 'durable-cleanup-unverified')
            finally:
                os.close(descriptor)
    except (TrialError, ContractError, OSError, ValueError, KeyError, TypeError, TimeoutError,
            subprocess.SubprocessError) as exc:
        report.update(result='failed', reason=str(exc) if isinstance(exc, (TrialError, ContractError)) else type(exc).__name__)
    durable_new(root / f'{phase}-report.json', encoded(report))
    return int(report['result'] != 'passed')


def adopt_descendants():
    # PR_SET_CHILD_SUBREAPER lets this Linux supervisor verify App Server exit
    # after the private Controller dies, without touching unrelated children.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'cannot adopt private worker descendants')


def reap_descendants(group, deadline):
    exits = []
    while True:
        try:
            pid, status = os.waitpid(-group, os.WNOHANG)
        except ChildProcessError:
            return exits
        if pid:
            exits.append(os.waitstatus_to_exitcode(status))
        elif monotonic() >= deadline:
            raise TrialError('private-worker-group-still-running')
        else:
            sleep(min(0.01, max(0, deadline - monotonic())))


def kill_group(group):
    try:
        os.killpg(group, signal.SIGKILL)
    except ProcessLookupError:
        pass


def launch_worker(root, phase, deadline):
    launched = monotonic()
    process = subprocess.Popen([sys.executable, '-m', MODULE, '--worker', phase, '--root', str(root)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        process.wait(timeout=max(0, deadline - monotonic() - 1))
        exited = monotonic()
        descendants = reap_descendants(process.pid, min(deadline - 0.5, exited + 2))
        return process.returncode, launched, exited, descendants, monotonic(), False
    except (subprocess.TimeoutExpired, TrialError, KeyboardInterrupt):
        kill_group(process.pid)
        process.wait(timeout=max(0.01, deadline - monotonic()))
        descendants = reap_descendants(process.pid, deadline)
        return process.returncode, launched, monotonic(), descendants, monotonic(), True


def run(evidence, variant):
    binary = native_binary()
    installed = subprocess.check_output([binary, '--version'], text=True, timeout=5).strip()
    require(installed == CODEX_VERSION, 'unreviewed-codex-version')
    native_auth()
    adopt_descendants()
    with evidence.open('x', encoding='utf-8') as output, TemporaryDirectory(prefix='continuum-controller-') as tmp:
        root = Path(tmp)
        started = monotonic()
        durable_new(root / 'grant.json', encoded({
            'started': started, 'deadline': started + 175, 'expiry': now() + 175, 'variant': variant,
        }))
        report = {'schema_version': 2, 'scenario': variant, 'codex': installed, 'wall_budget_seconds': 180,
                  'quota_policy_active': False, 'automatic_retries': 0, 'result': 'failed', 'workers': {}}
        phases = ('pause', 'resume', 'resume-again') if variant == 'repeat' else ('pause', 'resume')
        token_observations = {}
        for index, phase in enumerate(phases, 1):
            intentional_kill = variant == 'crash' and phase == 'pause'
            try:
                code, launched, exited, descendants, group_exited, timed_out = launch_worker(
                    root, phase, started + 180,
                )
            except (OSError, TrialError, subprocess.SubprocessError):
                report['stop_reason'] = 'worker-cleanup-unconfirmed'
                break
            row = {'exit_code': code, 'elapsed_seconds': exited - launched,
                   'orderly': code == 0 and not timed_out, 'descendant_exit_codes': descendants}
            report['workers'][phase] = row
            path = root / f'{phase}-report.json'
            if path.is_file():
                child = json.loads(path.read_bytes())
                entered = child.pop('worker_entered_at')
                ready = child.pop('controller_ready_at', None)
                child['controller_exec_to_entry_seconds'] = entered - launched
                if ready is not None:
                    child['controller_initialization_seconds'] = ready - launched
                checkpoint = next((entry['seconds'] for entry in child.get('timeline', ())
                                   if entry['event'] == 'checkpoint-committed'), None)
                if checkpoint is not None:
                    child['checkpoint_to_controller_exit_seconds'] = exited - started - checkpoint
                    child['checkpoint_to_group_exit_seconds'] = group_exited - started - checkpoint
                token_observations.update(child.get('token_observations', {}))
                row['evidence'] = child
            else:
                child = {}
            expected_code = -signal.SIGKILL if intentional_kill else 0
            expected_result = 'checkpoint-committed-before-kill' if intentional_kill else 'passed'
            expected_state = {'state': 'waiting' if index < len(phases) else 'completed',
                              'pending_wake': index < len(phases), 'pending_lease': False, 'attempts': index}
            settled_server = descendants == [0] if intentional_kill else (
                not descendants and child.get('servers_reaped', [{}])[0].get('orderly') is True
            )
            if (timed_out or code != expected_code or not settled_server
                    or child.get('result') != expected_result or child.get('durable_status') != expected_state):
                report['stop_reason'] = 'supervisor-timeout-or-interruption' if timed_out else phase + '-worker-failed'
                break
        else:
            report['result'] = 'passed'
        if report['result'] == 'failed' and report['stop_reason'] != 'worker-cleanup-unconfirmed':
            try:
                with closing(OfflineTaskStore(root / 'tasks.db', existing_only=True)) as store:
                    report['post_failure_durable_status'] = durable_status(store, failure=True)
            except (ContractError, OSError):
                report['post_failure_durable_status'] = {'state': 'unknown'}
        report['wall_seconds'] = monotonic() - started
        report['model_tokens'] = token_observations
        report['model_tokens_status'] = 'native-notification-counters' if token_observations else 'unknown'
        json.dump(report, output, indent=2)
        output.write('\n')
        output.flush()
        os.fsync(output.fileno())
    return int(report['result'] != 'passed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-approved', action='store_true')
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--worker', choices=('pause', 'resume', 'resume-again'))
    parser.add_argument('--scenario', choices=TRIALS)
    parser.add_argument('--root', type=Path)
    args = parser.parse_args()
    if args.worker and args.root and not args.run_approved and not args.evidence and not args.scenario:
        return worker(args.root, args.worker)
    if args.run_approved and args.evidence and not args.worker and not args.root:
        return run(args.evidence, args.scenario or 'graceful')
    parser.error('expected a single approved run or a private worker invocation')


if __name__ == '__main__':
    raise SystemExit(main())
