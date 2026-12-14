"""Foreground Codex runtime for one bounded local artifact in a dedicated checkout."""

import ast
import asyncio
from contextlib import contextmanager
from dataclasses import asdict
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import secrets
import stat
import subprocess
from tempfile import NamedTemporaryFile
from time import monotonic, time

from continuum.capture import capture_workspace, verify_workspace
from continuum.codec import canonical
from continuum.codex_adapter import MAX_REPLY_BYTES, limit_failure_fixture
from continuum.drain import BoundaryEvent, DrainEpisode, Signal
from continuum.lifecycle import (
    Action, ContractError, Event, ExecutionBinding, EXPERIMENTAL_PROVIDER, RequestContract, State,
    TERMINAL,
)
from continuum.operator import _events, _summary
from continuum.portability import CriterionEvidence
from experiments.live.controller_restart_live import CODEX_VERSION, authority_ref, native_auth, native_binary
from experiments.live.execution_control_trial import (
    EFFORTS, TOKEN_FIELDS, Rpc, TrialError, digest, durable_new, encoded, launch_config, require, running_server,
    setting_slug, settings, test_profile_hashes, verify_initial_scope, verify_profile_unchanged,
    verify_test_config,
)

CRITERIA = ('approved-new-file', 'required-content')
BEFORE_WRITE = 'operator-cancel-requested'
MAX_TEXT = 32 * 1024
TOOL_NAME = 'submit_artifact'
TOOL = {
    'type': 'function', 'name': TOOL_NAME,
    'description': 'Stage the complete text for the one approved new file. Call once.',
    'inputSchema': {'type':'object', 'additionalProperties':False, 'required':['content'],
                    'properties':{'content':{'type':'string'}}},
}
INSTRUCTIONS = ('Work on the original user request. The only callable tool is submit_artifact. '
                'Use it exactly once with the complete new file text. It stages a draft. '
                'Only Continuum may publish the one approved new file after verification.')


def timestamp():
    return int(time())


def key(task):
    return task.contract.task_id, task.contract.generation


def change(store, task, action, **fields):
    return store.apply(Event(*key(task), task.revision, task.attempt, action, timestamp(),
                             task.binding.binding_id, task.ownership_epoch, binding=task.binding, **fields))


@contextmanager
def owner(database):
    fd = os.open(database, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def approved_request(args, database):
    require(args.confirm is True and args.experimental is True and 30 <= args.seconds <= 180,
            'explicit-bounded-experimental-confirmation-required')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', args.task) is not None,
            'unsupported-experimental-task-id')
    require(setting_slug(args.model) and (args.effort == 'default' or args.effort in EFFORTS), 'explicit-model-and-effort-required')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\.(md|py)', args.target) is not None,
            'one-new-top-level-markdown-or-python-file-required')
    criteria = args.require_text
    require(1 <= len(criteria) <= 8 and all(text.strip() and len(text) <= 200 for text in criteria),
            'bounded-nonempty-completion-criteria-required')
    root, path = Path(args.workspace).absolute(), Path(args.request_file)
    mode = root.lstat()
    require(root.resolve() == root and stat.S_ISDIR(mode.st_mode) and mode.st_uid == os.getuid()
            and root not in database.parents and database.parent not in root.parents
            and root != database.parent, 'dedicated-workspace-required')
    require(not os.path.lexists(root / args.target), 'approved-file-already-exists')
    git_env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    git_env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS='0')
    ignore = subprocess.run(['git', '-C', str(root), 'check-ignore', '-q', '--', args.target],
                            env=git_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    require(ignore.returncode == 1, 'experimental-target-ignored-or-git-unavailable')
    require(path.is_file() and not path.is_symlink(), 'regular-request-file-required')
    with path.open('rb') as source:
        request = source.read(MAX_TEXT + 1)
    require(0 < len(request) <= MAX_TEXT and request.strip(), 'bounded-nonempty-request-required')
    return {'request': request.decode('utf-8'), 'workspace': str(root), 'target': args.target,
            'required_text': criteria, 'baseline': asdict(capture_workspace(root, (), explicitly_authorized=True)),
            'model': args.model, 'effort': None if args.effort == 'default' else args.effort, 'budget_seconds': args.seconds}


def native_environment():
    require(platform.system() == 'Linux' and os.getuid() != 0, 'unsupported-runtime-host')
    os_release = platform.freedesktop_os_release()
    require((os_release.get('ID'), os_release.get('VERSION_ID')) == ('ubuntu', '24.04'),
            'unsupported-runtime-os')
    binary = native_binary()
    require(subprocess.check_output([binary, '--version'], text=True, timeout=4).strip() == CODEX_VERSION,
            'unreviewed-codex-version')
    return binary, native_auth()


def default_database():
    base = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    if not base.is_absolute():
        raise ContractError('state directory must be absolute')
    return base / 'continuum' / 'tasks.db'


def request_record(store, task):
    row = store._row('SELECT payload,payload_digest FROM journal WHERE task_id=? AND generation=? AND revision=0',
                     key(task))
    require(row is not None and digest(row['payload'].encode()) == row['payload_digest'],
            'experimental-request-journal-unverified')
    record = json.loads(row['payload'])['experimental_request']
    require(digest(canonical(record).encode()) == task.contract.scope_digest
            and digest(record['request'].encode()) == task.contract.request_digest,
            'experimental-request-binding-mismatch')
    return record


def operator_status(store, task, *, database=None):
    reason = {
        State.REGISTERED: 'awaiting-first-turn',
        State.RUNNING: 'foreground-turn-or-finalization',
        State.DRAINING: 'stop-or-checkpoint-in-progress',
        State.WAITING: 'usage-limit-checkpoint-manual-recovery',
        State.BLOCKED: 'native-state-or-completion-unverified',
    }.get(task.state, task.state.value)
    foreground_turns_remaining = 0
    record = request_record(store, task)
    now = timestamp()
    foreground_expiry = record.get('foreground_expires_at', task.contract.expires_at)
    if database is not None and task.state in (State.REGISTERED, State.RUNNING, State.DRAINING):
        root = Path(record['session_root'])
        available = False
        if root.parent == Path(database).absolute().parent:
            try:
                with owner(root) as free:
                    available = not free
            except OSError:
                pass
        if not available:
            reason = 'controller-unavailable-review-native-state'
        elif task.state == State.RUNNING and now < foreground_expiry:
            approval = record.get('continuity', {})
            reserved = approval.get('canary_turns', 0) if approval.get('mode') == 'experimental-observation' else 0
            foreground_turns_remaining = max(0, task.contract.max_attempts - task.attempt - reserved)
    wake = store.pending_wake(*key(task), at=now) if task.wake_ref else None
    due = wake['due_at'] if wake and wake['id'] == task.wake_ref else None
    status = _summary(task, due) | {'mode': 'codex-experimental', 'task': key(task)[0], 'wait_reason': reason,
                                 'foreground_turns_remaining': foreground_turns_remaining,
                                 'next_recheck_at': due, 'next_resume_at': None, 'auto_resume': False}
    if approval := record.get('continuity'):
        from experiments.live.native_observation import integrated_status
        status.update(integrated_status(store, task, approval, foreground_expiry, now))
    return status


def operator_command(store, task, args, database):
    if args.command == 'status':
        if args.recovery:
            if task.state not in (State.WAITING, State.CANCELED, State.COMPLETED, State.BLOCKED):
                raise ContractError('experimental task is active')
            with owner(database) as free:
                require(free, 'experimental-controller-still-active')
                record = request_record(store, task)
                root = Path(record['workspace'])
                draft_path = None
                if task.checkpoint_ref:
                    capture = store.capture_evidence(*key(task))
                    verify_workspace(capture, root, explicitly_authorized=True,
                                     reject_ignored=record.get('mode') == 'native-workspace')
                    if capture.progress_ref.startswith('draft-sha256:'):
                        draft_path = Path(record['session_root']) / 'draft'
                        require(draft_path.is_file() and not draft_path.is_symlink()
                                and draft_path.stat().st_size <= MAX_TEXT
                                and capture.progress_ref == 'draft-sha256:' + digest(draft_path.read_bytes()),
                                'experimental-draft-integrity-mismatch')
                return operator_status(store, task) | {
                    'thread_id': task.binding.session_id, 'codex_home': str(Path(record['session_root']) / 'codex-home'),
                    'workspace': str(root), 'request': record['request'], 'target': record.get('target'),
                    'required_text': record['required_text'], 'allowed_changes': record.get('paths'), 'model': record['model'], 'effort': record['effort'],
                    'checkpoint_verified': task.checkpoint_ref is not None,
                    'terminal_turn_id': next((entry['evidence_ref'].removeprefix('native-turn:')
                        for entry in (json.loads(row['payload']).get('event', {})
                                      for row in reversed(store.history(*key(task))))
                        if entry.get('action') == Action.TURN_ENDED.value), None),
                    'verified_draft': str(draft_path) if draft_path is not None else None,
                    'manual_recovery': 'Inspect the exact native history and settle any effects before manual continuation.',
                }
        return operator_status(store, task, database=database)
    if args.command == 'history':
        return {'task': operator_status(store, task, database=database), 'events': _events(store.history(*key(task)))}
    revision = args.revision
    if revision is None and request_record(store, task).get('mode') == 'native-workspace':
        revision = task.revision
    if args.at is not None or args.confirm is not True or revision != task.revision or task.state in TERMINAL:
        raise ContractError('stale or terminal experimental task')
    if task.state in (State.RUNNING, State.REGISTERED, State.DRAINING):
        with owner(database) as free:
            if free:
                if task.state == State.REGISTERED:
                    task = change(store, task, Action.CANCEL)
                else:
                    # No foreground owner can settle the Turn. Preserve uncertainty.
                    task = change(store, task, Action.BLOCK, evidence_ref='controller-unavailable')
            elif task.state == State.RUNNING:
                last = _events(store.history(*key(task)))[-1]
                if last['action'] == Action.TURN_ENDED.value and task.contract.max_attempts == 1:
                    raise ContractError('experimental run is finalizing')
                task = change(store, task, Action.DRAIN, evidence_ref=BEFORE_WRITE)
            elif task.state == State.REGISTERED:
                task = change(store, task, Action.CANCEL)
        return operator_status(store, task)
    if task.state == State.BLOCKED:
        return operator_status(store, task)
    ticket = None
    if task.wake_ref and store._read_grant(task).get('live_advisory') is True:
        from continuum.systemd_wake import SystemdWake
        ticket, _ = SystemdWake(store, observation_only=True).scheduler._entry(task, task.updated_at)
    canceled = change(store, task, Action.CANCEL)
    if ticket is not None:
        from experiments.live.native_live_continuity import stop_timer
        stop_timer(ticket)
    return operator_status(store, canceled)


class ExperimentalRPC(Rpc):
    def __init__(self, process, trial):
        super().__init__(process, trial)
        if process is not None:
            trial.server_pid = process.pid

    async def submit(self, method, params):
        counts = self.trial.report['rpc_attempts']
        counts[method] = counts.get(method, 0) + 1
        self.trial.record(method + '-submitted')
        return await super().submit(method, params)

    async def event(self, message):
        method, params = message['method'], message.get('params', {})
        run = self.trial
        if 'id' in message:
            require(method == 'item/tool/call', 'unexpected-server-request')
            run.stage(params)
            await self.send({'id': message['id'], 'result': {'success': True, 'contentItems': [
                {'type': 'inputText', 'text': 'Draft staged. Continuum will independently verify it.'},
            ]}})
            return
        run.observe(method, params)


class Run:
    effect_type = 'dynamicToolCall'
    criteria = CRITERIA
    scope = 'one-local-new-file'

    def __init__(self, store, options, root, *, started=None, expiry=None):
        self.store, self.options, self.root = store, options, root
        self.workspace = Path(options['workspace'])
        self.draft = root / 'draft'
        self.started = monotonic() if started is None else started
        self.cleanup_deadline = self.started + options['budget_seconds']
        self.deadline = self.cleanup_deadline - 5
        self.expiry = timestamp() + options['budget_seconds'] if expiry is None else expiry
        self.task = self.thread_id = self.turn = self.terminal = self.call = self.draft_digest = None
        self.effects = {}
        self.limit_events = []
        self.error_seen = False
        self.interrupt = None
        self.verified_turns = []
        self.turn_receiving = False
        self.server_pid = None
        self.report = {'rpc_attempts': {}, 'timings_seconds': {}, 'native_retry_signals': 0}

    def remaining(self):
        left = self.deadline - monotonic()
        require(left > 0 and timestamp() < self.expiry, 'experimental-time-budget')
        return left

    def record(self, event):
        self.report['timings_seconds'][event] = round(monotonic() - self.started, 6)

    def measurements(self):
        if self.server_pid is not None:
            try:
                os.killpg(self.server_pid, 0)
            except ProcessLookupError:
                self.report['server_process_group_empty'] = True
            except PermissionError:
                self.report['server_process_group_empty'] = False
            else:
                self.report['server_process_group_empty'] = False
        return self.report | {'runtime_seconds': round(monotonic() - self.started, 6),
                              'native_turn_status': self.terminal['status'] if self.terminal else None,
                              'staged_effects': len(self.effects),
                              'unsettled_effects': sum(effect is None for effect in self.effects.values())}

    def stage(self, params):
        self.remaining()
        require(self.task is not None and self.store.get(*key(self.task)).state == State.RUNNING,
                'experimental-write-authority-closed')
        require(params.get('threadId') == self.thread_id and self.turn is not None
                and params.get('turnId') == self.turn and self.terminal is None and not self.error_seen,
                'foreign-or-late-draft-request')
        args, call = params.get('arguments'), params.get('callId')
        require(params.get('tool') == TOOL_NAME and params.get('namespace') is None
                and isinstance(call, str) and 0 < len(call) <= 128 and self.call is None
                and type(args) is dict and set(args) == {'content'} and isinstance(args['content'], str),
                'unsupported-or-duplicate-draft-request')
        raw = args['content'].encode('utf-8')
        require(0 < len(raw) <= MAX_TEXT and raw.strip() and b'\x00' not in raw, 'invalid-draft')
        durable_new(self.draft, raw)
        self.call, self.draft_digest = call, digest(raw)

    def observe(self, method, params):
        if method == 'thread/tokenUsage/updated':
            if params.get('threadId') == self.thread_id and self.turn and params.get('turnId') == self.turn:
                usage = params.get('tokenUsage', {}).get('total', {})
                self.report['native_token_totals'] = {
                    name: usage[name] for name in TOKEN_FIELDS if type(usage.get(name)) is int
                }
            return
        if method == 'account/updated':
            require(params.get('reason') == 'workspaceRoutingReady' and self.task is None,
                    'experimental-account-scope-changed')
            return
        if method in ('thread/goal/updated', 'thread/goal/cleared', 'thread/settings/updated', 'model/rerouted'):
            raise TrialError('native-ownership-or-settings-drift')
        if method == 'thread/status/changed':
            require(params['status']['type'] != 'active' or (self.thread_id is not None
                    and params.get('threadId') == self.thread_id and self.turn_receiving and self.terminal is None),
                    'unexpected-native-thread-activity')
            return
        if method not in ('turn/started', 'turn/completed', 'item/started', 'item/completed', 'error'):
            return
        require(self.task is not None and params.get('threadId') == self.thread_id
                and self.turn_receiving and self.terminal is None,
                'foreign-or-late-native-event')
        if method == 'turn/started':
            turn_id = params['turn']['id']
            require(self.turn is None and isinstance(turn_id, str) and 0 < len(turn_id) <= 128
                    and turn_id not in {identity for identity, _ in self.verified_turns},
                    'unexpected-native-turn')
            self.turn = turn_id
            self.record('turn-started')
            return
        if method == 'turn/completed':
            turn = params['turn']
            require(self.turn is not None and turn['id'] == self.turn
                    and turn['status'] in ('completed', 'failed', 'interrupted'), 'invalid-terminal-event')
            self.terminal = turn
            self.record('turn-terminal')
        else:
            require(self.turn is not None and params.get('turnId') == self.turn, 'foreign-native-turn')
            if method == 'error':
                require(len(self.limit_events) < 16, 'too-many-native-errors')
                self.error_seen = True
                if params.get('willRetry') is True:
                    self.report['native_retry_signals'] += 1
            else:
                item = params['item']
                require(item.get('type') in ('userMessage', 'agentMessage', 'reasoning', self.effect_type),
                        'unexpected-native-effect')
                if item['type'] != self.effect_type:
                    return
                self.observe_effect(method, item)
        self.limit_events.append({'method': method, 'params': params})

    def observe_effect(self, method, item):
        native_id = item.get('id')
        require(item.get('tool') == TOOL_NAME and item.get('namespace') is None
                and isinstance(native_id, str) and bool(native_id), 'unexpected-draft-item')
        if method == 'item/started':
            require(not self.effects, 'unexpected-parallel-draft-effects')
            self.effects[native_id] = None
        else:
            require(native_id == self.call and native_id in self.effects and self.effects[native_id] is None
                    and item.get('status') == 'completed', 'unsettled-draft-effect')
            self.effects[native_id] = item

    def bind(self, task_id, thread, binding, auth_ref):
        self.thread_id = thread['id']
        require(isinstance(self.thread_id, str) and bool(self.thread_id)
                and thread.get('ephemeral') is False and thread.get('status', {}).get('type') in ('idle', 'notLoaded'),
                'expected-new-idle-persistent-thread')
        require((binding['model'], binding['reasoningEffort']) == (self.options['model'], self.options['effort']),
                'approved-model-or-effort-mismatch')
        self.report['effective_settings'] = {key: binding[key] for key in ('model', 'reasoningEffort', 'serviceTier')}
        workspace_id = self.options['baseline']['root_digest']
        grant = 'experimental:' + secrets.token_hex(16)
        approved = self.options | {'session_root': str(self.root)}
        expires = self.expiry
        if approval := self.options.get('continuity'):
            approved['foreground_expires_at'] = self.expiry
            expires += approval['task_ttl_seconds'] - self.options['budget_seconds']
        request_hash = digest(approved['request'].encode())
        contract = RequestContract(task_id, 1, 'experimental-request:' + request_hash, self.scope,
                                   self.criteria, expires, self.options.get('max_turns', 1), True,
                                   request_hash, digest(canonical(approved).encode()),
                                   workspace_id, grant, ('read', 'write'), ('code',))
        execution = ExecutionBinding(EXPERIMENTAL_PROVIDER, auth_ref, self.thread_id, workspace_id,
                                     digest(encoded(binding)), 'experimental-local-controller',
                                     grant, 1, grant, ('read', 'write'), ('code',))
        self.task = self.store.register(contract, execution, timestamp(), experimental_request=approved)
        self.record('sqlite-request-registered')

    def turn_prompt(self):
        return self.options['request']

    async def run_turn(self, rpc, *, followup=None, reserved=None):
        self.remaining()
        if reserved is not None:
            require(followup is None and self.task.state == State.RUNNING, 'canary-reservation-required')
        elif followup is None:
            self.task = change(self.store, self.task, Action.START)
        else:
            current = self.store.get(*key(self.task))
            if current.state == State.DRAINING:
                return None
            try:
                self.task = change(self.store, current, Action.PILOT_TURN, evidence_ref=followup)
            except ContractError:
                if self.store.get(*key(current)).state == State.DRAINING:
                    return None
                raise
        # A cancellation committed first prevents this send. A cancellation
        # committed afterwards is handled as an exact-Turn interrupt.
        with self.store._transaction():
            current = self.store._load(key(self.task))
            if followup is not None and current.state == State.DRAINING:
                return None
            require(current == self.task and current.state == State.RUNNING, 'experimental-start-revoked')
            self.remaining()
            if reserved is not None:
                row = self.store._row('SELECT payload FROM journal WHERE task_id=? AND generation=? AND revision=?',
                                      (*key(current), current.revision))
                require(json.loads(row['payload'])['event']['action'] == Action.CANARY_TURN.value,
                        'canary-reservation-required')
                reserved()
            self.turn = self.terminal = self.interrupt = None
            self.effects.clear()
            self.limit_events.clear()
            self.error_seen = False
            self.turn_receiving = True
            params = {
                'threadId': self.thread_id,
                'input': [{'type': 'text', 'text': self.turn_prompt(), 'text_elements': []}],
            }
            if self.options['effort'] is not None:
                params['effort'] = self.options['effort']
            request = await rpc.submit('turn/start', params)
        result = await rpc.result(request, seconds=min(25, self.remaining()))
        acknowledged = result['turn']['id']
        require(isinstance(acknowledged, str) and bool(acknowledged), 'invalid-turn-receipt')
        while self.terminal is None:
            left = self.remaining()
            task = self.store.get(*key(self.task))
            if (task.state == State.DRAINING and self.interrupt is None and self.turn == acknowledged
                    and self.interrupt_ready()):
                self.interrupt = await rpc.submit('turn/interrupt', {'threadId': self.thread_id, 'turnId': self.turn})
            try:
                await rpc.read(min(1, left))
            except TimeoutError:
                continue
        require(self.turn == acknowledged, 'turn-acknowledgement-mismatch')
        if self.interrupt is not None:
            await rpc.result(self.interrupt, seconds=5)
        response = await rpc.ask('thread/read', {'threadId': self.thread_id, 'includeTurns': True}, seconds=10)
        await rpc.quiet(seconds=0.2)
        outcome = self.verify_terminal(response['thread'])
        self.turn_receiving = False
        return outcome

    def interrupt_ready(self):
        return all(item is not None for item in self.effects.values())

    def verify_effects(self, items):
        require(all(item is not None for item in self.effects.values())
                and [item for item in items if item['type'] == self.effect_type] == list(self.effects.values())
                and ((self.call is None and not self.effects) or (self.call in self.effects
                     and self.draft_digest == digest(self.read_draft()))), 'unverified-native-draft-effect')

    def verify_history(self, thread, *, one_new=False):
        require(thread.get('id') == self.thread_id and thread.get('ephemeral') is False
                and thread.get('status', {}).get('type') == 'idle' and type(thread['turns']) is list
                and len(thread['turns']) == len(self.verified_turns) + int(one_new),
                'native-thread-not-exact-and-idle')
        prior = thread['turns'][:-1] if one_new else thread['turns']
        require([(turn['id'], digest(encoded(turn))) for turn in prior] == self.verified_turns,
                'prior-native-turn-history-changed')

    def verify_terminal(self, thread):
        self.verify_history(thread, one_new=True)
        require(self.task.attempt == len(thread['turns']), 'native-turn-attempt-mismatch')
        turn = thread['turns'][-1]
        require(turn['id'] == self.turn and turn['status'] == self.terminal['status'],
                'persisted-native-turn-mismatch')
        items = turn['items']
        require(all(item.get('type') in ('userMessage', 'agentMessage', 'reasoning', self.effect_type)
                    for item in items), 'persisted-unexpected-effect')
        messages = [item['content'] for item in items if item['type'] == 'userMessage']
        require(len(messages) == 1 and len(messages[0]) == 1
                and messages[0][0].get('type') == 'text'
                and messages[0][0].get('text') == self.turn_prompt(), 'original-native-request-mismatch')
        self.verify_effects(items)
        terminal = turn['status']
        if terminal == 'failed':
            raw = encoded(self.limit_events)
            require(len(raw) <= MAX_REPLY_BYTES, 'usage-limit-transcript-too-large')
            limit_failure_fixture(raw, self.task.binding, thread, effect_type=self.effect_type)
            terminal = 'usage-limit'
        else:
            require(not self.error_seen, 'native-error-without-verified-terminal-limit')
            require(terminal == 'completed' or self.interrupt is not None, 'unapproved-native-interrupt')
        self.verified_turns.append((turn['id'], digest(encoded(turn))))
        if self.options.get('continuity', {}).get('mode') == 'experimental-observation':
            return terminal, digest(encoded([thread['id'], thread['turns']]))
        return terminal, digest(encoded(thread))

    def read_draft(self):
        require(self.draft.is_file() and not self.draft.is_symlink() and self.draft.stat().st_size <= MAX_TEXT,
                'unverified-local-draft')
        return self.draft.read_bytes()

    def publish(self, raw):
        # Stage on the destination filesystem, then link without overwriting.
        with NamedTemporaryFile(dir=self.workspace, prefix='.continuum-', mode='wb') as staged:
            staged.write(raw)
            staged.flush()
            os.fsync(staged.fileno())
            os.link(staged.name, self.workspace / self.options['target'], follow_symlinks=False)
        directory = os.open(self.workspace, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def commit_terminal(self):
        self.remaining()
        task = self.store.get(*key(self.task))
        # A concurrent cancel may win before the terminal receipt is committed.
        try:
            task = change(self.store, task, Action.TURN_ENDED, evidence_ref='native-turn:' + self.turn)
        except ContractError:
            newer = self.store.get(*key(self.task))
            if task.state != State.RUNNING or newer.state != State.DRAINING:
                raise
            task = change(self.store, newer, Action.TURN_ENDED, evidence_ref='native-turn:' + self.turn)
        return task

    def finalize(self, outcome, history):
        task = self.commit_terminal()
        baseline = capture_workspace(self.workspace, (), explicitly_authorized=True)
        require(canonical(asdict(baseline)) == canonical(self.options['baseline'])
                and not os.path.lexists(self.workspace / self.options['target']), 'workspace-baseline-drift')
        if task.state == State.DRAINING:
            return change(self.store, task, Action.CANCEL, evidence_ref='native-stop:' + history)
        if outcome == 'usage-limit':
            return self.park(task, history)
        require(outcome == 'completed' and self.draft_digest is not None, 'original-completion-unmet')
        raw = self.read_draft()
        require(digest(raw) == self.draft_digest, 'draft-digest-mismatch')
        text = raw.decode('utf-8')
        require(all(needle in text for needle in self.options['required_text']), 'required-content-missing')
        if self.options['target'].endswith('.py'):
            try:
                ast.parse(text, filename=self.options['target'])
            except (SyntaxError, ValueError) as exc:
                raise TrialError('python-syntax-invalid') from exc
        self.remaining()
        self.publish(raw)
        final = capture_workspace(self.workspace, (self.options['target'],), explicitly_authorized=True)
        require((final.root_digest, final.branch, final.head) == (baseline.root_digest, baseline.branch, baseline.head)
                and final.artifacts[0].status == '??' and final.artifacts[0].worktree_digest == self.draft_digest,
                'published-artifact-not-verified')
        return change(self.store, task, Action.COMPLETE, verified_criteria=CRITERIA,
                      evidence_ref='artifact:' + self.draft_digest)

    def park(self, task, history, *, paths=(), progress=None, canceled=False, manifest=None):
        if not canceled:
            task = change(self.store, task, Action.DRAIN, evidence_ref='terminal-usage-limit:' + history)
        at = task.updated_at
        episode = DrainEpisode(task, at=at, deadline=self.expiry, operations=(), inventory_complete=True,
                               inventory_receipt='settled-native-history:' + history)
        episode.accept(BoundaryEvent(episode.fence, 1, at, Signal.QUIESCENT, 'idle-owned-thread'), now=at)
        parked = episode.capture_experimental(
            self.store, task, at, root=self.workspace, allowed_paths=paths, native_history_ref='codex-history:' + history,
            progress_ref=progress or ('no-draft' if self.draft_digest is None else 'draft-sha256:' + self.draft_digest),
            next_action_ref='manual-recovery-only', criteria=tuple(CriterionEvidence(c, 'unknown') for c in self.criteria),
            data_classes=('code',), explicitly_authorized=True, expected_manifest=manifest,
            deadline=self.cleanup_deadline if manifest is not None else None,
        )
        if canceled:
            return change(self.store, parked, Action.CANCEL, evidence_ref='native-stop:' + history)
        return parked


async def execute_run(run, task_id, binary, auth):
    command, env, config = launch_config(binary, run.root, auth, model=run.options['model'],
                                         effort=run.options['effort'], instructions=INSTRUCTIONS)
    profile = test_profile_hashes(config.parent)
    async with running_server(command, env, run, rpc_type=ExperimentalRPC) as server:
        await verify_test_config(server)
        response = await server.ask('thread/start', {
            'cwd': str(run.workspace), 'ephemeral': False, 'environments': [], 'model': run.options['model'],
            'allowProviderModelFallback': False, 'sandbox': 'read-only', 'approvalPolicy': 'never',
            'developerInstructions': INSTRUCTIONS + ' Approved file: ' + run.options['target'],
            'dynamicTools': [TOOL],
        })
        binding = settings(response, profile, run.workspace)
        verify_initial_scope(binding)
        verify_profile_unchanged(config.parent, profile)
        initial_auth = authority_ref(auth)
        run.bind(task_id, response['thread'], binding, initial_auth)
        outcome, history = await run.run_turn(server)
        verify_profile_unchanged(config.parent, profile)
        require(authority_ref(auth) == initial_auth, 'chatgpt-auth-provenance-changed')
    run.record('app-server-exited')
    task = run.finalize(outcome, history)
    run.record('durable-outcome')
    return task


def run_cli(store, args, database):
    options = approved_request(args, database)
    with owner(database) as free:
        require(free and store._row('SELECT 1 FROM tasks WHERE task_id=?', (args.task,)) is None,
                'experimental-controller-or-task-already-exists')
        try:
            binary, auth = native_environment()
        except (TrialError, subprocess.SubprocessError) as exc:
            raise ContractError('experimental-native-environment-unavailable') from exc
        root = database.parent / ('codex-experimental-' + secrets.token_hex(12))
        root.mkdir(mode=0o700)
        return run_owned(Run(store, options, root), args.task, binary, auth, execute_run)


def run_owned(run, task_id, binary, auth, execute):
    store = run.store
    try:
        with owner(run.root) as free:
            require(free, 'experimental-task-owner-already-active')
            task = asyncio.run(execute(run, task_id, binary, auth))
        return operator_status(store, task) | {'execution': run.measurements()}
    except (TrialError, ContractError, OSError, ValueError, TypeError, KeyError, AttributeError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is TrialError else 'experimental-native-outcome-unverified'
        if run.task is None:
            return {'mode': 'codex-experimental', 'state': 'rejected', 'failure': reason,
                    'execution': run.measurements()}
        task = store.get(*key(run.task))
        if task.state == State.CANCELED and task.attempt == 0:
            return operator_status(store, task) | {'execution': run.measurements()}
        if task.state not in TERMINAL and task.state != State.WAITING:
            task = change(store, task, Action.BLOCK, evidence_ref=reason)
        return operator_status(store, task) | {'failure': reason, 'execution': run.measurements()}
