# M3.1 — Cooperative drain and safe boundary

Status: offline, single-caller fake-provider implementation; not a live pause adapter.

## Contract

A caller explicitly requests drain through the existing SimulationController and constructs DrainEpisode for the exact DRAINING snapshot. The episode binds task ID, generation, revision, attempt, binding ID and ownership epoch. The full original snapshot is checked against the store before persistence. An injected exclusive deadline must be later than entry time and no later than request authorization expiry.

The caller supplies a complete inventory assertion and receipt for at most 128 in-flight operations; each has a unique reference and read, mutation or unknown effect classification. Incomplete inventory blocks. All three effect classes require a settlement receipt: read-only does not imply idle or safe. Settlement means the trusted synthetic caller asserts a known terminal outcome and no unresolved side effect; it is not proof of success or authority to retry. Unknown outcome, unknown operation, or newly started operation after drain blocks. An empty inventory alone is insufficient.

BoundaryEvent is an immutable fenced event with sequence, event time, receipt and optional operation reference. Require contiguous sequence, unique receipts within the episode, nondecreasing event time, no future event and exact fence. Reject foreign, stale, duplicate or malformed events without advancing the accepted sequence. A valid explicit QUIESCENT event with no pending operations changes DRAINING to READY. Any subsequent accepted activity invalidates that boundary. A forced interruption always blocks, even when no pending operation is known. Deadline expiry (including after READY and before capture) blocks; receipt time is checked so late events cannot backdate readiness. Time is injected by the caller, not a trusted host clock.

## Persistence and limitations

persist rechecks the exact original snapshot and fake-provider capability. DRAINING yields a nonmutating waiting result. READY invokes the existing synthetic checkpoint path, whose store transaction atomically creates WAITING and wake intent. BLOCKED invokes the existing block transition and does not create a new checkpoint or wake. No actual wake scheduling occurs. A stale snapshot or duplicate persistence is rejected by the existing revision checks. The helper does not rewrite historical M1 simulation APIs; direct legacy checkpoint calls remain available only as mock fixtures.

The inventory, receipts, sequence and deadline are in-memory assertions. No durable drain episode, evidence authentication, physical process stop, atomic host quiescence lease or real artifact verification is implemented. The single caller must serialize delivery and persistence and reconcile missing events; this is not an event transport or concurrency primitive. The checkpoint still has M1 synthetic evidence; receipt provenance and durable capture are M3.2 work. An interrupted process may have had side effects that cannot be reconstructed. Never automatically replay, commit, roll back or kill an external operation. M3.4 must reconcile incomplete actions and recover conservatively after restart. The live M2/E-M0-02 gates remain mandatory.

See [evidence](../../evidence/m3/drain.md) and [recovery contract](recovery.md).

## M3.2 extension

The explicitly selected capture path retains accepted synthetic events and inventory and atomically binds them to an actual trusted shared-workspace manifest. See [capture contract](capture-contract.md). The earlier persist path remains a mock fixture; no live host quiescence or universal checkpoint enforcement is asserted.
