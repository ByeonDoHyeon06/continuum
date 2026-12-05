"""M5.4 offline Gemini CLI fixtures; no process, hook installation or dispatch."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from hashlib import sha256
import json
from uuid import UUID

from .adapters import Capability, Environment, Evidence, Level, Profile, _ref, _time
from .handoff import NativeContinuation, NATIVE_SIGNAL
from .lifecycle import ContractError, ExecutionBinding, _digest
from .portability import fingerprint

MAX_BYTES = 65536


@dataclass(frozen=True, slots=True)
class GeminiDiscovery:
    environment: Environment
    reviewed_at: int

    def __post_init__(self):
        if (type(self.environment) is not Environment
                or self.environment.provider not in ('gemini-cli', 'fake:gemini-cli')
                or self.environment.surface != 'cli'):
            raise ContractError('Gemini CLI target required')
        _time(self.reviewed_at)

    def describe(self):
        supported = {Capability.EVENTS, Capability.RESUME}
        if not self.environment.synthetic:
            supported.add(Capability.OBSERVATION)
        level = Level.MOCKED if self.environment.synthetic else Level.DOCUMENTED
        return Profile(self.environment, tuple(
            Evidence(c, level, 'gemini-offline:' + c.value, self.reviewed_at)
            if c in supported else Evidence(c, Level.UNKNOWN) for c in Capability))


def _binding(binding):
    if type(binding) is not ExecutionBinding or binding.provider != 'fake:gemini-cli':
        raise ContractError('synthetic Gemini binding required')
    try:
        if str(UUID(binding.session_id)) != binding.session_id:
            raise ValueError('not canonical')
    except ValueError as exc:
        raise ContractError('canonical session UUID required') from exc


def _pairs(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError('duplicate key')
        result[k] = v
    return result


def _constant(_):
    raise ValueError('invalid JSON constant')


def _parse(raw):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES:
        raise ContractError('invalid fixture length')
    try:
        obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                         parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ContractError('invalid fixture JSON') from exc
    if type(obj) is not dict:
        raise ContractError('invalid fixture object')
    return obj


class Signal(str, Enum):
    SESSION_RESUMED = 'session-resumed'
    SESSION_ENDED = 'session-ended'
    TOOL_STARTED = 'tool-started'
    TOOL_REPORTED = 'tool-reported'
    TURN_REPORTED = 'turn-reported'
    RETRY_ACTIVE = 'retry-active'


@dataclass(frozen=True, slots=True)
class HookReport:
    signal: Signal
    receipt_digest: str

    @property
    def quiescence_verified(self): return False

    @property
    def completion_verified(self): return False


def hook_fixture(raw, binding, cwd, transcript_digest):
    """Parse advisory subset. No operation ID or trusted effect receipt."""
    _binding(binding)
    _ref(cwd)
    _digest(transcript_digest)
    data = _parse(raw)
    path = data.get('transcript_path')
    _ref(path)
    if (data.get('session_id') != binding.session_id or data.get('cwd') != cwd
            or sha256(path.encode('utf-8')).hexdigest() != transcript_digest):
        raise ContractError('foreign session, workspace or transcript')
    stamp = data.get('timestamp')
    _ref(stamp)
    try:
        parsed = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if parsed.utcoffset() is None:
            raise ValueError('missing timezone')
    except ValueError as exc:
        raise ContractError('invalid hook timestamp') from exc
    event = data.get('hook_event_name')
    if event == 'SessionStart' and data.get('source') == 'resume':
        signal = Signal.SESSION_RESUMED
    elif event == 'SessionEnd':
        _ref(data.get('reason'))
        signal = Signal.SESSION_ENDED
    elif event in ('BeforeTool', 'AfterTool'):
        _ref(data.get('tool_name'))
        if type(data.get('tool_input')) is not dict:
            raise ContractError('invalid tool input')
        if event == 'AfterTool' and type(data.get('tool_response')) is not dict:
            raise ContractError('invalid tool response')
        signal = Signal.TOOL_STARTED if event == 'BeforeTool' else Signal.TOOL_REPORTED
    elif event == 'AfterAgent':
        active = data.get('stop_hook_active')
        if type(active) is not bool:
            raise ContractError('invalid retry state')
        signal = Signal.RETRY_ACTIVE if active else Signal.TURN_REPORTED
    else:
        raise ContractError('unsupported hook fixture')
    return HookReport(signal, sha256(raw).hexdigest())


@dataclass(frozen=True, slots=True)
class Settings:
    cwd: str
    model: str
    approval_mode: str
    effective_config_digest: str

    def __post_init__(self):
        for value in (self.cwd, self.model, self.approval_mode):
            _ref(value)
        _digest(self.effective_config_digest)


@dataclass(frozen=True, slots=True)
class FixtureAuthority:
    continuation_digest: str
    binding_digest: str
    original_settings_digest: str
    exclusive_idle: bool
    effects_settled: bool
    native_retry_absent: bool

    def __post_init__(self):
        for value in (self.continuation_digest, self.binding_digest,
                      self.original_settings_digest):
            _digest(value)
        if any(type(v) is not bool for v in (self.exclusive_idle,
                                             self.effects_settled,
                                             self.native_retry_absent)):
            raise ContractError('invalid fixture authority')


@dataclass(frozen=True, slots=True)
class ResumeCandidate:
    argv: tuple[str, ...]
    cwd: str

    @property
    def execution_authorized(self): return False


def resume_candidate(binding, continuation, settings, authority):
    _binding(binding)
    if (type(continuation) is not NativeContinuation
            or type(continuation.schema_version) is not int or continuation.schema_version != 1
            or continuation.binding_digest != fingerprint(binding)
            or continuation.session_id != binding.session_id
            or continuation.ownership_epoch != binding.ownership_epoch
            or continuation.signal != NATIVE_SIGNAL):
        raise ContractError('native continuation mismatch')
    for value in (continuation.task_id, continuation.native_history_ref):
        _ref(value)
    for value in (continuation.generation, continuation.revision,
                  continuation.attempt, continuation.ownership_epoch):
        _time(value)
    if not continuation.generation or not continuation.attempt:
        raise ContractError('invalid continuation fence')
    _digest(continuation.checkpoint_digest)
    if (type(settings) is not Settings or type(authority) is not FixtureAuthority
            or authority.continuation_digest != fingerprint(continuation)
            or authority.binding_digest != fingerprint(binding)
            or authority.original_settings_digest != fingerprint(settings)
            or not authority.exclusive_idle or not authority.effects_settled
            or not authority.native_retry_absent):
        raise ContractError('settings or native authority unresolved')
    # Restore exact session without a model/approval override or a new prompt.
    return ResumeCandidate(('gemini', '--resume', binding.session_id), settings.cwd)


def quota_diagnostic():
    """Public /stats is documented; no stable verified machine quota contract."""
    return {'support': 'unknown', 'coverage_complete': False,
            'eligible_to_resume': None, 'windows': [],
            'issues': ['machine-quota-contract-unverified']}
