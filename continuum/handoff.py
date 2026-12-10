"""M3.3 bounded offline handoff candidates; no inference or execution authority."""
from dataclasses import dataclass
from hashlib import sha256

from .capture import CaptureEvidence
from .codec import encode, validate_task
from .lifecycle import ContractError, State, Task, _integer, is_restart_trial
from .portability import TransferIntent, _check_common, fingerprint

MAX_PACKET_BYTES = 32768
NATIVE_SIGNAL = 'Continue the original task in this session; preserve its scope and criteria.'


def _text(value, limit=4096):
    if type(value) is not str or not value.strip() or len(value)>limit or '\x00' in value:
        raise ContractError('invalid bounded handoff text')
    try: raw=value.encode('utf-8')
    except UnicodeError as e: raise ContractError('invalid handoff encoding') from e
    if len(raw)>limit: raise ContractError('handoff text byte limit exceeded')
    return raw


def _source(task,evidence,now,*,restart_trial=False):
    _integer(now)
    if type(task) is not Task or type(evidence) is not CaptureEvidence:
        raise ContractError('invalid handoff source')
    validate_task(task); evidence.validate()
    c=task.contract; s=evidence.source; cp=evidence.checkpoint()
    eligible = is_restart_trial(task) if restart_trial else (
        task.binding is not None and task.binding.provider.startswith('fake:'))
    if (task.state!=State.WAITING or not eligible
            or task.binding!=s.binding or c!=s.contract or task.ownership_epoch!=s.ownership_epoch
            or task.attempt!=s.attempt or task.revision<=s.revision or not task.updated_at<=now<c.expires_at
            or task.attempt>=c.max_attempts or (task.checkpoint_ref,task.checkpoint_digest)!=(cp.checkpoint_id,fingerprint(cp))):
        raise ContractError('stale or incompatible handoff source')
    return cp


@dataclass(frozen=True, slots=True)
class NativeContinuation:
    task_id: str
    generation: int
    revision: int
    attempt: int
    ownership_epoch: int
    binding_digest: str
    checkpoint_digest: str
    session_id: str
    native_history_ref: str
    signal: str = NATIVE_SIGNAL
    schema_version: int = 1


def native_continuation(task,evidence,now,*,restart_trial=False):
    """Local routing metadata and fixed signal only. Never creates a new session."""
    cp=_source(task,evidence,now,restart_trial=restart_trial)
    return NativeContinuation(task.contract.task_id,task.contract.generation,task.revision,
                              task.attempt,task.ownership_epoch,fingerprint(task.binding),
                              fingerprint(cp),task.binding.session_id,evidence.native_history_ref)


@dataclass(frozen=True, slots=True)
class SemanticNote:
    kind: str
    text: str

    def __post_init__(self):
        if self.kind not in ('progress','next-action','risk'):
            raise ContractError('unsupported semantic note kind')
        _text(self.text,2048)


@dataclass(frozen=True, slots=True)
class CriterionReport:
    criterion: str
    status: str  # reported source status; destination must independently verify


@dataclass(frozen=True, slots=True)
class HandoffPacket:
    task_id: str
    generation: int
    source_revision: int
    source_attempt: int
    source_epoch: int
    intent_digest: str
    checkpoint_digest: str
    artifact_manifest_digest: str
    request: str
    scope: str
    criteria: tuple[CriterionReport,...]
    notes: tuple[SemanticNote,...]
    schema_version: int = 1


def preview_transfer(task,evidence,intent,now,*,request,scope,notes=(),semantic_needed=False):
    """Build a local review candidate, not a transfer, approval, or prompt submission.

    Caller supplies exact original text and sanitized supplementary notes. The
    note channel is untrusted data; it cannot change authority or criteria.
    """
    cp=_source(task,evidence,now)
    if type(intent) is not TransferIntent or not intent.destination_provider.startswith('fake:'):
        raise ContractError('synthetic transfer intent required')
    _check_common(task,intent,cp,now)
    b=task.binding; c=task.contract
    if ((intent.source_binding_id,intent.source_epoch,intent.source_revision,intent.source_attempt)!=
            (b.binding_id,task.ownership_epoch,task.revision,task.attempt)
            or intent.destination_provider==b.provider or intent.approval_ref in (b.authority_ref,c.authorization_ref)):
        raise ContractError('fresh distinct destination intent required')
    if type(semantic_needed) is not bool or type(notes) is not tuple or len(notes)>3 or any(type(n) is not SemanticNote for n in notes) or len({n.kind for n in notes})!=len(notes) or bool(notes)!=semantic_needed:
        raise ContractError('invalid or unnecessary semantic notes')
    required={'request','scope'} | ({'semantic-notes'} if notes else set())
    if not required<=set(cp.data_classes) or not required<=set(b.data_classes) or not required<=set(intent.data_classes):
        raise ContractError('handoff disclosure not permitted')
    if (sha256(_text(request)).hexdigest(),sha256(_text(scope)).hexdigest())!=(c.request_digest,c.scope_digest):
        raise ContractError('original request or scope digest mismatch')
    packet=HandoffPacket(c.task_id,c.generation,task.revision,task.attempt,task.ownership_epoch,
                         fingerprint(intent),fingerprint(cp),cp.artifact_manifest_digest,request,scope,
                         tuple(CriterionReport(x.criterion,x.status) for x in cp.criteria),notes)
    if len(encode(packet).encode('ascii'))>MAX_PACKET_BYTES:
        raise ContractError('handoff packet byte limit exceeded')
    return packet


def verify_reviewed(packet,task,evidence,intent,now,*,reviewed_digest):
    """Verify exact reviewed bytes and current source/intent; no launch permission.

    Digest is an assertion supplied by the trusted reviewing caller, not an
    authenticated approval. Real approval and single-use execution are M5.
    """
    if type(packet) is not HandoffPacket:
        raise ContractError('invalid handoff packet')
    candidate=preview_transfer(task,evidence,intent,now,request=packet.request,scope=packet.scope,
                               notes=packet.notes,semantic_needed=bool(packet.notes))
    if packet!=candidate or fingerprint(candidate)!=reviewed_digest:
        raise ContractError('handoff differs from reviewed candidate')
    return True
