"""M5.2 offline Codex App Server request planning and fixture replay.

No transport, subprocess, account access or execution authority.
"""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json

from .adapters import Capability, Environment, Evidence, Level, Profile, _ref, _time
from .codex_telemetry import inspect, ProbeError
from .handoff import NativeContinuation, NATIVE_SIGNAL
from .lifecycle import ContractError, ExecutionBinding, _digest
from .portability import fingerprint

MAX_REPLY_BYTES = 65536
_SETTINGS = ('model','modelProvider','cwd','approvalPolicy','approvalsReviewer',
             'sandbox','serviceTier','reasoningEffort')


@dataclass(frozen=True, slots=True)
class CodexDiscovery:
    environment: Environment
    reviewed_at: int

    def __post_init__(self):
        if type(self.environment) is not Environment or self.environment.provider not in ('codex','fake:codex') or self.environment.surface!='app-server':
            raise ContractError('Codex App Server target required')
        _time(self.reviewed_at)

    def describe(self):
        documented={Capability.OBSERVATION,Capability.RESET,Capability.EVENTS,
                    Capability.RESUME,Capability.CANCELLATION,Capability.NATIVE_CONTINUATION}
        # A fixture parser is not a complete capability: do not claim safe
        # pause, settings preservation, native coordination or real resume.
        mocked={Capability.OBSERVATION,Capability.RESUME}
        supported=mocked if self.environment.synthetic else documented
        level=Level.MOCKED if self.environment.synthetic else Level.DOCUMENTED
        return Profile(self.environment,tuple(
            Evidence(c,level,'codex-offline:'+c.value,self.reviewed_at) if c in supported
            else Evidence(c,Level.UNKNOWN) for c in Capability))


class GoalState(str, Enum):
    ABSENT='absent'
    ACTIVE='active'
    PAUSED='paused'
    UNKNOWN='unknown'


def _binding(binding):
    if type(binding) is not ExecutionBinding or binding.provider!='fake:codex':
        raise ContractError('synthetic Codex binding required')
    _ref(binding.session_id)


def _native(binding,continuation):
    _binding(binding)
    if (type(continuation) is not NativeContinuation or continuation.schema_version!=1
            or continuation.binding_digest!=fingerprint(binding)
            or continuation.session_id!=binding.session_id
            or continuation.ownership_epoch!=binding.ownership_epoch
            or continuation.signal!=NATIVE_SIGNAL):
        raise ContractError('native continuation does not match binding')
    for v in (continuation.task_id,continuation.native_history_ref): _ref(v)
    for v in (continuation.generation,continuation.revision,continuation.attempt,continuation.ownership_epoch): _time(v)
    if not continuation.generation or not continuation.attempt:
        raise ContractError('invalid continuation fence')
    _digest(continuation.checkpoint_digest)


def read_request(binding,continuation,*,include_turns=False):
    _native(binding,continuation)
    if type(include_turns) is not bool:
        raise ContractError('invalid history selection')
    return {'id':1,'method':'thread/read','params':{'threadId':binding.session_id,'includeTurns':include_turns}}


def resume_request(binding,continuation):
    _native(binding,continuation)
    return {'id':2,'method':'thread/resume','params':{'threadId':binding.session_id,'excludeTurns':True}}


def interrupt_candidate(binding,turn_id,*,explicitly_requested=False):
    _binding(binding); _ref(turn_id)
    if explicitly_requested is not True:
        raise ContractError('interrupt requires explicit synthetic request')
    return {'id':4,'method':'turn/interrupt','params':{'threadId':binding.session_id,'turnId':turn_id}}


def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError('duplicate')
        result[k]=v
    return result


def _constant(_):
    raise ValueError('invalid constant')


def _parse(raw,request_id):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_REPLY_BYTES:
        raise ContractError('invalid fixture response length')
    try:
        msg=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique,parse_constant=_constant)
    except (ValueError,UnicodeError,RecursionError) as e:
        raise ContractError('invalid fixture JSON') from e
    if (type(msg) is not dict or type(msg.get('id')) is not int or msg['id']!=request_id
            or 'error' in msg or 'method' in msg or type(msg.get('result')) is not dict):
        raise ContractError('unexpected fixture RPC response')
    return msg['result']


def _thread(result,session,statuses):
    thread=result.get('thread')
    if (type(thread) is not dict or thread.get('id')!=session or thread.get('ephemeral') is not False
            or type(thread.get('status')) is not dict or thread['status'].get('type') not in statuses):
        raise ContractError('thread identity or state unverified')
    return thread


def read_thread_fixture(binding, raw):
    _binding(binding)
    return _thread(_parse(raw,1),binding.session_id,('idle','notLoaded'))


def resumed_settings_fixture(binding, raw):
    _binding(binding)
    result = _parse(raw,2)
    _thread(result,binding.session_id,('idle',))
    return result


def started_turn_fixture(raw):
    turn = _parse(raw,3).get('turn')
    if type(turn) is not dict or turn.get('status') != 'inProgress':
        raise ContractError('start acknowledgement has no active turn')
    _ref(turn.get('id'))
    return turn['id']


def settings_digest(result):
    """Digest of a restricted response subset, not full effective settings."""
    if type(result) is not dict or any(k not in result for k in _SETTINGS):
        raise ContractError('missing settings subset')
    selected={k:result[k] for k in _SETTINGS}
    for key in ('model','modelProvider','cwd','approvalsReviewer'):
        _ref(selected[key])
    for key in ('serviceTier','reasoningEffort'):
        if selected[key] is not None: _ref(selected[key])
    if type(selected['approvalPolicy']) not in (str,dict) or type(selected['sandbox']) is not dict or type(selected['sandbox'].get('type')) is not str:
        raise ContractError('invalid settings subset')
    try:
        raw=json.dumps(selected,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
    except (TypeError,ValueError,RecursionError) as e:
        raise ContractError('invalid settings subset') from e
    if len(raw)>MAX_REPLY_BYTES: raise ContractError('settings subset exceeds bound')
    return sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class FixtureAuthority:
    continuation_digest: str
    read_digest: str
    resume_digest: str
    account_ref: str
    authority_fingerprint: str
    config_fingerprint: str
    workspace_id: str
    settings_subset_digest: str
    exclusive_idle: bool
    effects_settled: bool
    goal: GoalState

    def __post_init__(self):
        for v in (self.continuation_digest,self.read_digest,self.resume_digest,self.settings_subset_digest): _digest(v)
        for v in (self.account_ref,self.authority_fingerprint,self.config_fingerprint,self.workspace_id): _ref(v)
        if type(self.exclusive_idle) is not bool or type(self.effects_settled) is not bool or type(self.goal) is not GoalState:
            raise ContractError('invalid synthetic authority')


def continuation_candidate(binding,continuation,read_reply,resume_reply,authority):
    """Pure synthetic transcript review; never sends a turn or grants execution."""
    _native(binding,continuation)
    read=_parse(read_reply,1); resumed=_parse(resume_reply,2)
    _thread(read,binding.session_id,('idle','notLoaded'))
    _thread(resumed,binding.session_id,('idle',))
    if type(authority) is not FixtureAuthority or (
        authority.continuation_digest,authority.read_digest,authority.resume_digest,
        authority.account_ref,authority.authority_fingerprint,authority.config_fingerprint,authority.workspace_id
    )!=(fingerprint(continuation),sha256(read_reply).hexdigest(),sha256(resume_reply).hexdigest(),
        binding.account_ref,binding.authority_fingerprint,binding.config_fingerprint,binding.workspace_id):
        raise ContractError('fixture authority mismatch')
    if not authority.exclusive_idle or not authority.effects_settled or authority.goal!=GoalState.ABSENT:
        raise ContractError('native ownership or goal unresolved')
    if settings_digest(resumed)!=authority.settings_subset_digest:
        raise ContractError('settings subset changed')
    return {'id':3,'method':'turn/start','params':{'threadId':binding.session_id,
                'input':[{'type':'text','text':NATIVE_SIGNAL,'text_elements':[]}]}}


def quota_fixture(raw,received_at):
    """Reuses the redacted M2 diagnostic; not executable telemetry."""
    try:
        return inspect(_parse(raw,5),received_at)
    except ProbeError as e:
        raise ContractError('invalid quota diagnostic fixture') from e


def limit_failure_fixture(raw, binding, thread, *, effect_type='fileChange'):
    """Verify a terminal usage-limit transcript and settled local file items."""
    from .lifecycle import EXPERIMENTAL_PROVIDER
    if not (type(binding) is ExecutionBinding and binding.provider == EXPERIMENTAL_PROVIDER
            and effect_type in ('dynamicToolCall', 'fileChange')):
        _binding(binding)
        if effect_type != 'fileChange':
            raise ContractError('unsupported limit effect type')
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_REPLY_BYTES:
        raise ContractError('invalid limit transcript length')
    try:
        events = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ContractError('invalid limit transcript') from exc
    if type(events) is not list or not 2 <= len(events) <= 128:
        raise ContractError('invalid limit event inventory')
    turn = thread['turns'][-1]
    _ref(turn.get('id'))
    error = turn.get('error')
    if (turn.get('status') != 'failed' or type(error) is not dict
            or error.get('codexErrorInfo') != 'usageLimitExceeded'):
        raise ContractError('persisted terminal usage limit required')
    started, settled = {}, {}
    denied = False
    for index, event in enumerate(events):
        params = event.get('params') if type(event) is dict and 'id' not in event else None
        if type(params) is not dict or params.get('threadId') != binding.session_id:
            raise ContractError('foreign limit event')
        method = event.get('method')
        if method == 'turn/completed':
            terminal = params.get('turn')
            if (index != len(events) - 1 or not denied or type(terminal) is not dict
                    or terminal.get('id') != turn['id'] or terminal.get('status') != 'failed'
                    or type(terminal.get('error')) is not dict
                    or terminal['error'].get('codexErrorInfo') != 'usageLimitExceeded'):
                raise ContractError('terminal limit event mismatch')
            break
        if params.get('turnId') != turn['id']:
            raise ContractError('foreign limit turn')
        if method == 'error':
            code = params.get('error')
            if type(code) is not dict or code.get('codexErrorInfo') != 'usageLimitExceeded' or denied:
                raise ContractError('unexpected error in limit transcript')
            if type(params.get('willRetry')) is not bool:
                raise ContractError('missing native retry state')
            denied = not params['willRetry']
            continue
        item = params.get('item')
        if (method not in ('item/started', 'item/completed') or type(item) is not dict
                or item.get('type') != effect_type):
            raise ContractError('unsupported or unsettled limit effect')
        item_id = item.get('id')
        _ref(item_id)
        if method == 'item/started' and item_id not in started and not denied:
            started[item_id] = item
        elif (method == 'item/completed' and item_id in started and item_id not in settled
              and item.get('status') == 'completed'):
            settled[item_id] = item
        else:
            raise ContractError('unsettled limit item')
    else:
        raise ContractError('missing terminal limit notification')
    items = turn.get('items')
    if (type(items) is not list or any(type(item) is not dict or item.get('type')
            not in ('userMessage', 'agentMessage', 'reasoning', effect_type) for item in items)
            or set(started) != set(settled)
            or [item for item in items if item['type'] == effect_type] != list(settled.values())):
        raise ContractError('unsettled persisted limit effects')


def reactive_reset_hint_fixture(raw, account_ref, received_at):
    result = _parse(raw, 5)
    view = quota_fixture(raw, received_at)
    limiting = [window for window in view['windows'] if window['remaining'] == 0]
    if (result.get('accountId') != account_ref or view['ordinary_usage_allowed'] is not False
            or not limiting or any(w['reset_at'] is None or w['reset_at'] <= received_at for w in limiting)):
        raise ContractError('reactive fixture reset hint unverified')
    return max(window['reset_at'] for window in limiting)


def reactive_quota_fixture(raw, account_ref, received_at):
    """Test-only read of the provider shape. The live M2 diagnostic never grants eligibility."""
    result = _parse(raw, 5)
    view = quota_fixture(raw, received_at)
    return (result.get('accountId') == account_ref and view['ordinary_usage_allowed'] is True
            and len(view['windows']) == 2
            and {window['duration_minutes'] for window in view['windows']} == {300, 10080}
            and all(window['remaining'] > 0 and window['reset_at'] is not None
                    and window['reset_at'] > received_at for window in view['windows'])
            and not {'provider-limit-reached-reported', 'spend-control-reached', 'legacy-alias-unresolved',
                     'bucket-id-mismatch'} & set(view['issues']))
