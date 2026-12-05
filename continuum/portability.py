"""Offline handoff candidates; receipts are trusted references, not host proof."""
from dataclasses import asdict, dataclass, replace
import hashlib
import json

from .lifecycle import (ContractError, ExecutionBinding, State, Task, _digest,
                        _integer, _ref, _refs, validate_binding)


def fingerprint(value):
    encoded = json.dumps(asdict(value), sort_keys=True, separators=(',', ':'),
                         ensure_ascii=True, allow_nan=False).encode('ascii')
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class CriterionEvidence:
    criterion: str
    status: str
    evidence_ref: str | None = None

    def __post_init__(self):
        _ref(self.criterion)
        if self.status not in ('unknown', 'passed', 'failed'):
            raise ContractError('invalid criterion status')
        if self.status != 'unknown' or self.evidence_ref is not None:
            _ref(self.evidence_ref)


@dataclass(frozen=True, slots=True)
class PortableCheckpoint:
    checkpoint_id: str
    task_id: str
    generation: int
    request_digest: str
    scope_digest: str
    source_binding_id: str
    source_epoch: int
    artifact_manifest_ref: str
    artifact_manifest_digest: str
    created_at: int
    criteria: tuple[CriterionEvidence, ...]
    progress_ref: str
    next_action_ref: str
    blockers: tuple[str, ...]
    unresolved_operations: tuple[str, ...]
    receipt_refs: tuple[str, ...]
    data_classes: tuple[str, ...]
    schema_version: int = 1

    def __post_init__(self):
        for v in (self.checkpoint_id, self.task_id, self.source_binding_id,
                  self.artifact_manifest_ref, self.progress_ref, self.next_action_ref):
            _ref(v)
        for v in (self.request_digest, self.scope_digest, self.artifact_manifest_digest):
            _digest(v)
        _integer(self.generation, 1)
        _integer(self.source_epoch, 1)
        _integer(self.created_at)
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ContractError('unsupported checkpoint schema')
        if type(self.criteria) is not tuple or not self.criteria or not all(isinstance(c, CriterionEvidence) for c in self.criteria):
            raise ContractError('invalid checkpoint criteria')
        _refs(tuple(c.criterion for c in self.criteria))
        for v in (self.blockers, self.unresolved_operations, self.receipt_refs, self.data_classes):
            _refs(v)


@dataclass(frozen=True, slots=True)
class TransferIntent:
    transfer_id: str
    task_id: str
    generation: int
    source_binding_id: str
    source_epoch: int
    source_revision: int
    source_attempt: int
    checkpoint_digest: str
    destination_provider: str
    destination_account_ref: str
    destination_workspace_id: str
    destination_config_fingerprint: str
    destination_authority_fingerprint: str
    approval_ref: str
    allowed_actions: tuple[str, ...]
    data_classes: tuple[str, ...]
    expires_at: int
    schema_version: int = 1

    def __post_init__(self):
        for v in (self.transfer_id, self.task_id, self.source_binding_id, self.destination_provider,
                  self.destination_account_ref, self.destination_workspace_id,
                  self.destination_config_fingerprint, self.destination_authority_fingerprint,
                  self.approval_ref):
            _ref(v)
        for v, minimum in ((self.generation, 1), (self.source_epoch, 1), (self.source_revision, 0),
                           (self.source_attempt, 1), (self.expires_at, 1)):
            _integer(v, minimum)
        _digest(self.checkpoint_digest)
        _refs(self.allowed_actions)
        _refs(self.data_classes)
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ContractError('unsupported transfer schema')


def _check_common(task, intent, checkpoint, at):
    _integer(at)
    if not isinstance(intent, TransferIntent) or not isinstance(checkpoint, PortableCheckpoint):
        raise ContractError('invalid transfer input')
    c = task.contract
    if at < task.updated_at or at >= min(c.expires_at, intent.expires_at) or intent.expires_at > c.expires_at:
        raise ContractError('transfer time or approval expiry invalid')
    if task.attempt >= c.max_attempts:
        raise ContractError('attempt budget exhausted')
    if (intent.task_id, intent.generation) != (c.task_id, c.generation):
        raise ContractError('transfer task mismatch')
    if (checkpoint.task_id, checkpoint.generation, checkpoint.request_digest, checkpoint.scope_digest) != (c.task_id, c.generation, c.request_digest, c.scope_digest):
        raise ContractError('checkpoint scope mismatch')
    if (checkpoint.source_binding_id, checkpoint.source_epoch) != (intent.source_binding_id, intent.source_epoch):
        raise ContractError('checkpoint source mismatch')
    if checkpoint.checkpoint_id != task.checkpoint_ref or fingerprint(checkpoint) != intent.checkpoint_digest or task.checkpoint_digest != intent.checkpoint_digest:
        raise ContractError('checkpoint reference or digest mismatch')
    if checkpoint.created_at > at or set(x.criterion for x in checkpoint.criteria) != set(c.criteria):
        raise ContractError('checkpoint time or criteria mismatch')
    if checkpoint.unresolved_operations or checkpoint.blockers:
        raise ContractError('unresolved operations or blockers')
    if intent.destination_workspace_id != c.workspace_id:
        raise ContractError('cross-workspace transfer unsupported')
    if not set(intent.allowed_actions) <= set(c.allowed_actions) or not set(checkpoint.data_classes) <= set(intent.data_classes) <= set(c.data_classes):
        raise ContractError('transfer expands authority or disclosure')


def prepare_transfer(task: Task, intent: TransferIntent, checkpoint: PortableCheckpoint, at: int,
                     *, source_quiescence_ref: str, native_stop_ref: str, workspace_verified_ref: str) -> Task:
    """Pure candidate for atomic source fencing after caller verifies approval and receipts."""
    if task.state != State.WAITING or task.binding is None:
        raise ContractError('source must be waiting with an active binding')
    _check_common(task, intent, checkpoint, at)
    for ref in (source_quiescence_ref, native_stop_ref, workspace_verified_ref):
        _ref(ref)
    source = task.binding
    if (intent.source_binding_id, intent.source_epoch, intent.source_revision, intent.source_attempt) != (source.binding_id, task.ownership_epoch, task.revision, task.attempt):
        raise ContractError('stale source or transfer intent')
    if intent.destination_provider == source.provider or intent.approval_ref in (source.authority_ref, task.contract.authorization_ref):
        raise ContractError('distinct provider and fresh approval required')
    if not set(checkpoint.data_classes) <= set(source.data_classes):
        raise ContractError('source disclosure not authorized')
    return replace(task, state=State.TRANSFERRING, binding=None,
                   ownership_epoch=task.ownership_epoch + 1, wake_ref=None,
                   revision=task.revision + 1, updated_at=at,
                   pending_transfer_digest=fingerprint(intent), last_transfer_ref=intent.transfer_id,
                   transfer_receipts=(source_quiescence_ref, native_stop_ref, workspace_verified_ref))


def bind_destination(task: Task, intent: TransferIntent, checkpoint: PortableCheckpoint,
                     destination: ExecutionBinding, at: int, *, session_receipt_ref: str,
                     artifact_verified_ref: str, quota_ready: bool) -> Task:
    """Pure candidate; no creation or launch of a destination session here."""
    if task.state != State.TRANSFERRING or task.binding is not None:
        raise ContractError('no pending transfer')
    _check_common(task, intent, checkpoint, at)
    if task.pending_transfer_digest != fingerprint(intent) or task.ownership_epoch != intent.source_epoch + 1 or task.revision != intent.source_revision + 1 or task.attempt != intent.source_attempt:
        raise ContractError('stale or changed transfer intent')
    _ref(session_receipt_ref)
    _ref(artifact_verified_ref)
    if quota_ready is not True:
        raise ContractError('destination quota not ready')
    validate_binding(task.contract, destination)
    if destination.binding_id == intent.source_binding_id or destination.ownership_epoch != task.ownership_epoch:
        raise ContractError('destination owner mismatch')
    if (destination.provider, destination.account_ref, destination.workspace_id,
        destination.config_fingerprint, destination.authority_fingerprint, destination.authority_ref,
        destination.allowed_actions, destination.data_classes) != (
        intent.destination_provider, intent.destination_account_ref, intent.destination_workspace_id,
        intent.destination_config_fingerprint, intent.destination_authority_fingerprint, intent.approval_ref,
        intent.allowed_actions, intent.data_classes):
        raise ContractError('destination differs from approved binding')
    return replace(task, binding=destination, state=State.RESUMING, revision=task.revision + 1,
                   attempt=task.attempt + 1, updated_at=at, pending_transfer_digest=None,
                   transfer_receipts=task.transfer_receipts + (session_receipt_ref, artifact_verified_ref))
