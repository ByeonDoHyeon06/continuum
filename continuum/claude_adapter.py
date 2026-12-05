"""M5.3 restricted Claude Code fixtures. No hook installation or process execution."""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
import math
from uuid import UUID

from .adapters import Capability, Environment, Evidence, Level, Profile, _ref, _time
from .handoff import NativeContinuation, NATIVE_SIGNAL
from .lifecycle import ContractError, ExecutionBinding, _digest
from .portability import fingerprint

MAX_BYTES=65536


@dataclass(frozen=True, slots=True)
class ClaudeDiscovery:
    environment: Environment
    reviewed_at: int

    def __post_init__(self):
        if type(self.environment) is not Environment or self.environment.provider not in ('claude-code','fake:claude-code') or self.environment.surface!='cli':
            raise ContractError('Claude Code CLI target required')
        _time(self.reviewed_at)

    def describe(self):
        documented={Capability.OBSERVATION,Capability.RESET,Capability.EVENTS,
                    Capability.RESUME,Capability.EXHAUSTION}
        mocked={Capability.OBSERVATION,Capability.EVENTS,Capability.RESUME,Capability.EXHAUSTION}
        supported=mocked if self.environment.synthetic else documented
        level=Level.MOCKED if self.environment.synthetic else Level.DOCUMENTED
        return Profile(self.environment,tuple(Evidence(c,level,'claude-offline:'+c.value,self.reviewed_at)
                       if c in supported else Evidence(c,Level.UNKNOWN) for c in Capability))


def _pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError('duplicate')
        result[k]=v
    return result


def _constant(_):
    raise ValueError('invalid constant')


def _parse(raw):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_BYTES:
        raise ContractError('invalid fixture length')
    try:
        data=json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_constant)
    except (ValueError,UnicodeError,RecursionError) as e:
        raise ContractError('invalid fixture JSON') from e
    if type(data) is not dict: raise ContractError('invalid fixture object')
    return data


def _binding(binding):
    if type(binding) is not ExecutionBinding or binding.provider!='fake:claude-code':
        raise ContractError('synthetic Claude binding required')
    try:
        if str(UUID(binding.session_id))!=binding.session_id: raise ValueError('not canonical')
    except ValueError as e: raise ContractError('canonical session UUID required') from e


def _identity(data,binding,cwd):
    _binding(binding); _ref(cwd)
    if data.get('session_id')!=binding.session_id or data.get('cwd')!=cwd:
        raise ContractError('foreign session or workspace')


def quota_fixture(raw,binding,cwd,received_at):
    _time(received_at)
    data=_parse(raw); _identity(data,binding,cwd)
    limits=data.get('rate_limits')
    if limits is None: limits={}
    if type(limits) is not dict: raise ContractError('invalid rate limits')
    issues={'coverage-unverified','measurement-time-unknown','precision-unknown','account-binding-unverified'}
    if set(limits)-{'five_hour','seven_day'}: issues.add('additional-limits-unverified')
    windows=[]
    for key in ('five_hour','seven_day'):
        w=limits.get(key)
        if w is None:
            issues.add(key+'-absent'); continue
        if type(w) is not dict: raise ContractError('invalid rate window')
        used=w.get('used_percentage')
        if type(used) not in (int,float) or not 0<=used<=100 or not math.isfinite(used):
            raise ContractError('invalid used percentage')
        reset=w.get('resets_at')
        if reset is None: issues.add(key+'-reset-unknown')
        else:
            _time(reset)
            if reset<=received_at: issues.add(key+'-reset-elapsed')
        windows.append({'window':key,'unit':'percent','remaining':100-used,'capacity':100,
                        'reset_at':reset,'measured_at':None,'error':None})
    return {'support':'unknown','coverage_complete':False,'eligible_to_resume':None,
            'received_at':received_at,'windows':windows,'issues':sorted(issues)}


class Signal(str, Enum):
    SESSION_RESUMED='session-resumed'
    TOOL_STARTED='tool-started'
    TOOL_REPORTED='tool-reported'
    TOOL_UNCERTAIN='tool-uncertain'
    TURN_ENDED='turn-ended'
    NATIVE_CONFLICT='native-conflict'
    BOUNDARY_UNKNOWN='boundary-unknown'
    EXHAUSTED='exhausted'
    FAILURE='failure'


@dataclass(frozen=True, slots=True)
class HookReport:
    signal: Signal
    receipt_digest: str
    operation_digest: str | None = None

    @property
    def quiescence_verified(self): return False

    @property
    def completion_verified(self): return False


def hook_fixture(raw,binding,cwd,transcript_digest):
    data=_parse(raw); _identity(data,binding,cwd); _digest(transcript_digest)
    path=data.get('transcript_path'); _ref(path)
    if sha256(path.encode('utf-8')).hexdigest()!=transcript_digest:
        raise ContractError('foreign transcript reference')
    event=data.get('hook_event_name')
    op=None
    if event=='SessionStart':
        if data.get('source')!='resume': raise ContractError('not a resume hook')
        signal=Signal.SESSION_RESUMED
    elif event in ('PreToolUse','PostToolUse','PostToolUseFailure'):
        tool=data.get('tool_use_id'); _ref(tool)
        op=sha256(tool.encode('utf-8')).hexdigest()
        signal={'PreToolUse':Signal.TOOL_STARTED,'PostToolUse':Signal.TOOL_REPORTED,
                'PostToolUseFailure':Signal.TOOL_UNCERTAIN}[event]
    elif event=='Stop':
        active=data.get('stop_hook_active')
        if type(active) is not bool: raise ContractError('invalid stop state')
        bg,cron=data.get('background_tasks'),data.get('session_crons')
        if any(x is not None and type(x) is not list for x in (bg,cron)):
            raise ContractError('invalid stop inventory')
        if active or bg or cron: signal=Signal.NATIVE_CONFLICT
        elif bg is None or cron is None: signal=Signal.BOUNDARY_UNKNOWN
        else: signal=Signal.TURN_ENDED
    elif event=='StopFailure':
        error=data.get('error'); _ref(error)
        signal=Signal.EXHAUSTED if error=='rate_limit' else Signal.FAILURE
    else: raise ContractError('unsupported hook fixture')
    return HookReport(signal,sha256(raw).hexdigest(),op)


@dataclass(frozen=True, slots=True)
class Settings:
    cwd: str
    model: str
    effort: str
    permission_mode: str

    def __post_init__(self):
        for v in (self.cwd,self.model,self.effort,self.permission_mode): _ref(v)


class NativeState(str, Enum):
    ABSENT='absent'
    ACTIVE='active'
    SCHEDULED='scheduled'
    UNKNOWN='unknown'


@dataclass(frozen=True, slots=True)
class FixtureAuthority:
    continuation_digest: str
    binding_digest: str
    original_settings_digest: str
    surface: str
    exclusive_idle: bool
    effects_settled: bool
    native_state: NativeState

    def __post_init__(self):
        for v in (self.continuation_digest,self.binding_digest,self.original_settings_digest): _digest(v)
        _ref(self.surface)
        if type(self.exclusive_idle) is not bool or type(self.effects_settled) is not bool or type(self.native_state) is not NativeState:
            raise ContractError('invalid fixture authority')


@dataclass(frozen=True, slots=True)
class ResumeCandidate:
    argv: tuple[str,...]
    cwd: str

    @property
    def execution_authorized(self): return False


def resume_candidate(binding,continuation,settings,authority):
    _binding(binding)
    if (type(continuation) is not NativeContinuation or type(continuation.schema_version) is not int
            or continuation.schema_version!=1 or continuation.session_id!=binding.session_id
            or continuation.binding_digest!=fingerprint(binding)
            or continuation.ownership_epoch!=binding.ownership_epoch or continuation.signal!=NATIVE_SIGNAL):
        raise ContractError('native continuation mismatch')
    for v in (continuation.task_id,continuation.native_history_ref): _ref(v)
    for v in (continuation.generation,continuation.revision,continuation.attempt,continuation.ownership_epoch): _time(v)
    if not continuation.generation or not continuation.attempt: raise ContractError('invalid continuation fence')
    _digest(continuation.checkpoint_digest)
    if (type(settings) is not Settings or type(authority) is not FixtureAuthority
            or authority.continuation_digest!=fingerprint(continuation)
            or authority.binding_digest!=fingerprint(binding)
            or authority.original_settings_digest!=fingerprint(settings)
            or authority.surface!='interactive-cli' or not authority.exclusive_idle
            or not authority.effects_settled or authority.native_state!=NativeState.ABSENT):
        raise ContractError('settings or native authority unresolved')
    return ResumeCandidate(('claude','--resume',binding.session_id,NATIVE_SIGNAL),settings.cwd)
