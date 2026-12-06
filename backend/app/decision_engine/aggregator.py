"""Application logic that combines individual decisions into one overall result.

Combination rules (deterministic, conservative):
  * any applicable condition FALSE            -> NOT_ELIGIBLE
  * else any applicable condition UNKNOWN/ERROR -> INSUFFICIENT_INFORMATION
  * else all applicable conditions TRUE         -> ELIGIBLE
  * no applicable conditions at all             -> NO_APPLICABLE_POLICY
A FALSE outranks UNKNOWN because one unmet hard requirement already decides
the outcome, whatever the missing values turn out to be.
"""

from app.decision_engine.models import conditions_for_category
from app.decision_engine.schemas import (
    BooleanDecision,
    ChoiceDecision,
    CombinedDecision,
    ScoreDecision,
    TruthValue,
    Verdict,
)


def combine_decisions(
    *,
    subject: str,
    booleans: list[BooleanDecision],
    choice: ChoiceDecision | None,
    scores: list[ScoreDecision],
) -> CombinedDecision:
    target = choice.selected if choice and choice.selected else None
    if target is None and choice and len(choice.options) == 1:
        target = choice.options[0]

    if choice and choice.requested_category_not_defined:
        applicable: list[BooleanDecision] = []
    elif target:
        applicable = conditions_for_category(target, booleans)
    else:
        # No category selected: either the policy has no categories, or every
        # category is excluded. In both cases all conditions are relevant.
        applicable = list(booleans)

    passed = [d.requirement for d in applicable if d.outcome == TruthValue.TRUE]
    failed = [d.requirement for d in applicable if d.outcome == TruthValue.FALSE]
    missing = sorted({d.attribute.replace("_", " ") for d in applicable
                      if d.outcome in (TruthValue.UNKNOWN, TruthValue.ERROR)})
    has_error = any(d.outcome == TruthValue.ERROR for d in applicable)

    if not applicable:
        verdict = Verdict.NO_APPLICABLE_POLICY
    elif failed:
        verdict = Verdict.NOT_ELIGIBLE
    elif missing:
        verdict = Verdict.INSUFFICIENT_INFORMATION
    else:
        verdict = Verdict.ELIGIBLE

    label = target or subject or "the request"
    summaries = {
        Verdict.ELIGIBLE: f"All {len(passed)} conditions for {label} are met.",
        Verdict.NOT_ELIGIBLE: f"{len(failed)} condition(s) for {label} are not met.",
        Verdict.INSUFFICIENT_INFORMATION: f"Cannot decide {label} yet; missing: {', '.join(missing)}.",
        Verdict.NO_APPLICABLE_POLICY: f"No checkable conditions for {label} were found in the documents.",
    }
    return CombinedDecision(
        subject=subject,
        target_category=target,
        verdict=verdict,
        boolean_decisions=booleans,
        choice=choice,
        scores=scores,
        passed_conditions=passed,
        failed_conditions=failed,
        missing_information=missing,
        requires_human_review=verdict in (Verdict.INSUFFICIENT_INFORMATION, Verdict.NO_APPLICABLE_POLICY)
        or has_error,
        summary=summaries[verdict],
    )
