"""M2.7a opt-in diagnostics; never return or change an execution decision."""
from dataclasses import dataclass
from enum import Enum

from .baseline import BaselineConfig, evaluate_baseline
from .context_eta import PhaseHistory, advise
from .eta import TimingProfile
from .lifecycle import ContractError
from .reserve import Decision
from .usage import ObservationBuffer, ref, timestamp


class ShadowStatus(str, Enum):
    DISABLED = 'disabled'
    NOT_APPLICABLE = 'not-applicable'
    ABSTAINED = 'abstained'
    COMPARED = 'compared'
    ERROR = 'error'


@dataclass(frozen=True, slots=True)
class ShadowReport:
    """Redacted diagnostic, not an action, receipt, or verified outcome."""
    status: ShadowStatus
    reason: str
    evaluated_at: int
    cohort: int = 0
    fits: int = 0
    would_continue: bool = False
    schema_version: int = 1


def inspect_shadow(buffer, costs, now, *, opted_in=False, profile=None, history=None,
                   phase=None, phase_elapsed=None, task_ref=None, config=BaselineConfig()):
    """Explicitly invoked after baseline evaluation; no callback into the controller.

    Recompute the baseline using the same immutable inputs; a caller must keep
    buffer access serialized. Only a mocked DRAIN is eligible for diagnostics.
    Disabled calls never access the history or evaluate the predictor.
    """
    timestamp(now)
    if type(opted_in) is not bool:
        raise ContractError('invalid shadow opt-in')
    if not opted_in:
        return ShadowReport(ShadowStatus.DISABLED,'opt-in-required',now)
    if type(buffer) is not ObservationBuffer or not buffer.scope.provider.startswith('fake:'):
        return ShadowReport(ShadowStatus.NOT_APPLICABLE,'synthetic-scope-required',now)
    baseline = evaluate_baseline(buffer,costs,now,config)
    if baseline.decision != Decision.DRAIN:
        return ShadowReport(ShadowStatus.NOT_APPLICABLE,'baseline-not-drain',now)
    if (type(profile) is not TimingProfile or type(history) is not PhaseHistory or
            profile != history.profile or profile.scope != buffer.scope):
        return ShadowReport(ShadowStatus.ABSTAINED,'matching-profile-required',now)
    try:
        ref(phase); ref(task_ref); timestamp(phase_elapsed)
        result = advise(buffer,costs,now,history=history,phase=phase,
                        phase_elapsed=phase_elapsed,task_ref=task_ref)
        # The only report fields are bounded aggregate counts and allowlisted
        # reason codes. No task/phase/account refs or exception text escape.
        reasons = {'observation-unavailable','phase-age-unavailable','inventory-mismatch',
                   'window-unavailable','lag-risk-unavailable','insufficient-phase-history',
                   'next-operation-risk','joint-completion-likely','joint-completion-below-threshold'}
        if (result.reason not in reasons or type(result.allow) is not bool or
                type(result.samples) is not int or type(result.fits) is not int or
                not 0 <= result.fits <= result.samples <= 4096 or
                result.allow != (result.reason == 'joint-completion-likely')):
            raise ContractError('invalid shadow diagnostic')
        status = (ShadowStatus.COMPARED if result.reason in
                  ('joint-completion-likely','joint-completion-below-threshold') else ShadowStatus.ABSTAINED)
        return ShadowReport(status,result.reason,now,result.samples,result.fits,result.allow)
    except Exception:
        # A research advisor failure is isolated; do not log potentially sensitive details.
        return ShadowReport(ShadowStatus.ERROR,'advisor-failed',now)
