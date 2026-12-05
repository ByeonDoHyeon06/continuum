"""M5.1 descriptive adapter capability contract; never execution authority."""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from .codec import decode, encode, MAX_INT
from .lifecycle import ContractError


def _ref(value):
    if type(value) is not str or not value.strip() or len(value)>256 or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ContractError('invalid adapter reference')


def _time(value):
    if type(value) is not int or not 0<=value<=MAX_INT:
        raise ContractError('invalid adapter time')


class Capability(str, Enum):
    OBSERVATION='observation'
    RESET='reset'
    EVENTS='events'
    BOUNDARY='boundary'
    PAUSE='pause'
    CHECKPOINT='checkpoint'
    RESUME='resume'
    SETTINGS='settings'
    EXHAUSTION='exhaustion'
    RECONCILIATION='reconciliation'
    SCHEDULER='scheduler'
    COMPLETION='completion'
    CANCELLATION='cancellation'
    NATIVE_CONTINUATION='native-continuation'
    NATIVE_COORDINATION='native-coordination'


class Level(str, Enum):
    UNKNOWN='unknown'
    UNSUPPORTED='unsupported'
    DOCUMENTED='documented'
    MOCKED='mocked'
    VERIFIED='verified'


class Mode(str, Enum):
    PROACTIVE='proactive'
    NATIVE='native'
    REACTIVE='reactive'
    MANUAL='manual'


_REQUIRED = {
    Mode.PROACTIVE: (Capability.OBSERVATION,Capability.RESET,Capability.EVENTS,
        Capability.BOUNDARY,Capability.PAUSE,Capability.CHECKPOINT,Capability.RESUME,
        Capability.SETTINGS,Capability.RECONCILIATION,Capability.SCHEDULER,
        Capability.COMPLETION,Capability.CANCELLATION,Capability.NATIVE_COORDINATION),
    Mode.NATIVE: (Capability.RESUME,Capability.SETTINGS,Capability.RECONCILIATION,
        Capability.COMPLETION,Capability.CANCELLATION,Capability.NATIVE_CONTINUATION,
        Capability.NATIVE_COORDINATION),
    Mode.REACTIVE: (Capability.CHECKPOINT,Capability.RESUME,Capability.SETTINGS,
        Capability.EXHAUSTION,Capability.RECONCILIATION,Capability.SCHEDULER,
        Capability.COMPLETION,Capability.CANCELLATION,Capability.NATIVE_COORDINATION),
    Mode.MANUAL: (),
}


@dataclass(frozen=True, slots=True)
class Environment:
    provider: str
    version: str
    host_ref: str
    os: str
    auth_mode: str
    surface: str

    def __post_init__(self):
        for v in (self.provider,self.version,self.host_ref,self.os,self.auth_mode,self.surface):
            _ref(v)
        if self.provider.startswith('fake:') and not self.provider[5:].strip():
            raise ContractError('invalid fake provider')

    @property
    def synthetic(self):
        return self.provider.startswith('fake:')


@dataclass(frozen=True, slots=True)
class Evidence:
    capability: Capability
    level: Level
    evidence_ref: str | None = None
    observed_at: int | None = None
    expires_at: int | None = None

    def __post_init__(self):
        if type(self.capability) is not Capability or type(self.level) is not Level:
            raise ContractError('invalid capability evidence')
        if self.level==Level.UNKNOWN:
            if any(x is not None for x in (self.evidence_ref,self.observed_at,self.expires_at)):
                raise ContractError('unknown capability cannot assert evidence')
            return
        _ref(self.evidence_ref); _time(self.observed_at)
        if self.level==Level.VERIFIED and self.expires_at is None:
            raise ContractError('verified evidence needs expiry')
        if self.expires_at is not None:
            _time(self.expires_at)
            if self.expires_at<=self.observed_at:
                raise ContractError('invalid evidence interval')


@dataclass(frozen=True, slots=True)
class Profile:
    environment: Environment
    evidence: tuple[Evidence,...]
    schema_version: int = 1

    def __post_init__(self):
        if type(self.environment) is not Environment or type(self.schema_version) is not int or self.schema_version!=1:
            raise ContractError('invalid adapter profile schema')
        if type(self.evidence) is not tuple or any(type(e) is not Evidence for e in self.evidence):
            raise ContractError('invalid capability inventory')
        if tuple(e.capability for e in self.evidence)!=tuple(Capability):
            raise ContractError('incomplete, duplicate or unordered capability inventory')
        for e in self.evidence:
            if (self.environment.synthetic and e.level==Level.VERIFIED
                    or not self.environment.synthetic and e.level==Level.MOCKED):
                raise ContractError('evidence does not match environment')


@dataclass(frozen=True, slots=True)
class Gap:
    capability: Capability
    reason: str


@dataclass(frozen=True, slots=True)
class Assessment:
    mode: Mode
    synthetic: bool
    declared_requirements_met: bool
    gaps: tuple[Gap,...]

    @property
    def execution_authorized(self):
        # Negotiation is never a grant, even for complete verified declarations.
        return False


def assess(profile,expected,mode,now):
    """Evaluate supplied declarations, not their authenticity or launch safety."""
    if type(profile) is not Profile or type(expected) is not Environment or type(mode) is not Mode:
        raise ContractError('invalid capability assessment')
    _time(now)
    if profile.environment!=expected:
        raise ContractError('adapter environment mismatch')
    encode(profile)
    by_capability={e.capability:e for e in profile.evidence}
    required_level=Level.MOCKED if expected.synthetic else Level.VERIFIED
    gaps=[]
    for cap in _REQUIRED[mode]:
        e=by_capability[cap]
        if e.level!=required_level:
            reason=e.level.value
        elif e.observed_at>now:
            reason='future-evidence'
        elif e.expires_at is not None and now>=e.expires_at:
            reason='expired-evidence'
        else:
            continue
        gaps.append(Gap(cap,reason))
    return Assessment(mode,expected.synthetic,not gaps,tuple(gaps))


class DiscoveryAdapter(Protocol):
    def describe(self) -> Profile: ...


@dataclass(frozen=True, slots=True)
class Conformance:
    profile: Profile
    assessments: tuple[Assessment,...]


def check_discovery(adapter,expected,now):
    """Reusable offline contract check. Calls describe twice and nothing else.

    Stable values cannot prove absence of side effects or genuine evidence.
    Use only trusted local/mock adapters; no automatic provider discovery.
    """
    if type(expected) is not Environment:
        raise ContractError('invalid expected environment')
    _time(now)
    first=adapter.describe()
    if type(first) is not Profile or first.environment!=expected:
        raise ContractError('unexpected adapter profile')
    if decode(Profile,encode(first))!=first:
        raise ContractError('invalid profile wire roundtrip')
    second=adapter.describe()
    if type(second) is not Profile or second!=first:
        raise ContractError('unstable adapter discovery')
    return Conformance(first,tuple(assess(first,expected,mode,now) for mode in Mode))
