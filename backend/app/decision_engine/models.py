"""Individual System 1 decision models. All functions are pure and deterministic."""

import re
from collections.abc import Iterable, Sequence

from app.decision_engine.schemas import (
    BooleanDecision,
    CategoryEvaluation,
    CategoryStatus,
    ChoiceDecision,
    EvidenceClassification,
    EvidenceLabel,
    Operator,
    PolicyCategory,
    PolicyCondition,
    Scalar,
    ScoreBand,
    ScoreDecision,
    TruthValue,
    UserFact,
    ValueType,
)

_TRUE_WORDS = {"true", "yes", "y", "1"}
_FALSE_WORDS = {"false", "no", "n", "0", "none"}

_OPERATOR_TEXT = {
    Operator.EQ: "equal to",
    Operator.NEQ: "not equal to",
    Operator.GT: "greater than",
    Operator.GTE: "at least",
    Operator.LT: "less than",
    Operator.LTE: "at most",
    Operator.IN: "one of",
    Operator.NOT_IN: "not one of",
    Operator.IS_TRUE: "true",
    Operator.IS_FALSE: "false",
}


class _Uncomparable(Exception):
    """The user value cannot be interpreted with the condition's value type."""


def _to_number(value: Scalar) -> float:
    if isinstance(value, bool):
        raise _Uncomparable(f"{value!r} is not a number")
    if isinstance(value, int | float):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    if not match:
        raise _Uncomparable(f"{value!r} is not a number")
    return float(match.group())


def _to_bool(value: Scalar) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _TRUE_WORDS:
        return True
    if text in _FALSE_WORDS:
        return False
    raise _Uncomparable(f"{value!r} is not a yes/no value")


def _to_text(value: Scalar) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())


def _coerce(value: Scalar, value_type: ValueType) -> Scalar:
    if value_type == ValueType.NUMBER:
        return _to_number(value)
    if value_type == ValueType.BOOLEAN:
        return _to_bool(value)
    return _to_text(value)


def _as_list(value: Scalar | list[Scalar] | None) -> list[Scalar]:
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def describe_requirement(condition: PolicyCondition) -> str:
    if condition.operator in (Operator.IS_TRUE, Operator.IS_FALSE):
        return f"{condition.attribute} must be {_OPERATOR_TEXT[condition.operator]}"
    value = condition.value
    shown = ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)
    return f"{condition.attribute} {_OPERATOR_TEXT[condition.operator]} {shown}"


def _compare(op: Operator, user: Scalar, target: Scalar | list[Scalar] | None, vt: ValueType) -> bool:
    if op == Operator.IS_TRUE:
        return _to_bool(user) is True
    if op == Operator.IS_FALSE:
        return _to_bool(user) is False
    if op in (Operator.IN, Operator.NOT_IN):
        options = [_coerce(v, vt) for v in _as_list(target)]
        hit = _coerce(user, vt) in options
        return hit if op == Operator.IN else not hit
    if target is None or isinstance(target, list):
        raise _Uncomparable("condition has no single comparison value")
    u, t = _coerce(user, vt), _coerce(target, vt)
    if op == Operator.EQ:
        return u == t
    if op == Operator.NEQ:
        return u != t
    if vt != ValueType.NUMBER:
        raise _Uncomparable("ordering comparison requires numbers")
    return {
        Operator.GT: u > t,  # type: ignore[operator]
        Operator.GTE: u >= t,  # type: ignore[operator]
        Operator.LT: u < t,  # type: ignore[operator]
        Operator.LTE: u <= t,  # type: ignore[operator]
    }[op]


# ---------------------------------------------------------------- Boolean model
def evaluate_condition(condition: PolicyCondition, facts: dict[str, UserFact]) -> BooleanDecision:
    """Boolean decision: does the user satisfy this single policy condition?

    Missing or uninterpretable information yields UNKNOWN - never a guessed TRUE/FALSE.
    """
    requirement = describe_requirement(condition)
    fact = facts.get(condition.attribute)
    base = dict(
        condition_id=condition.id,
        category=condition.category,
        question=f"Does the user satisfy: {condition.description}?",
        attribute=condition.attribute,
        requirement=requirement,
        source=condition.source,
    )
    if fact is None or fact.value is None or (isinstance(fact.value, str) and not fact.value.strip()):
        return BooleanDecision(
            **base,
            user_value=None,
            outcome=TruthValue.UNKNOWN,
            explanation=f"The question does not state {condition.attribute.replace('_', ' ')}.",
        )
    try:
        satisfied = _compare(condition.operator, fact.value, condition.value, condition.value_type)
    except _Uncomparable as exc:
        return BooleanDecision(
            **base,
            user_value=fact.value,
            outcome=TruthValue.UNKNOWN,
            explanation=f"Could not compare the provided value: {exc}.",
        )
    return BooleanDecision(
        **base,
        user_value=fact.value,
        outcome=TruthValue.TRUE if satisfied else TruthValue.FALSE,
        explanation=(
            f"{condition.attribute} = {fact.value!r}; requirement '{requirement}' is "
            f"{'met' if satisfied else 'not met'}."
        ),
    )


def conditions_for_category(category: str, decisions: Iterable[BooleanDecision]) -> list[BooleanDecision]:
    """Decisions that apply to a category: its own conditions plus global (category=None) ones."""
    key = category.strip().lower()
    return [d for d in decisions if d.category is None or d.category.strip().lower() == key]


def evaluate_category(category: str, decisions: Sequence[BooleanDecision]) -> CategoryEvaluation:
    relevant = conditions_for_category(category, decisions)
    passed = [d.condition_id for d in relevant if d.outcome == TruthValue.TRUE]
    failed = [d.condition_id for d in relevant if d.outcome == TruthValue.FALSE]
    unknown = [d.condition_id for d in relevant if d.outcome in (TruthValue.UNKNOWN, TruthValue.ERROR)]
    if failed:
        status = CategoryStatus.EXCLUDED
    elif unknown or not relevant:
        status = CategoryStatus.UNDETERMINED
    else:
        status = CategoryStatus.QUALIFIES
    return CategoryEvaluation(category=category, status=status, passed=passed, failed=failed, unknown=unknown)


# ---------------------------------------------------------------- Score model
def score_category(category: str, decisions: Sequence[BooleanDecision]) -> ScoreDecision:
    """Score decision: how strongly does the policy support the outcome for this category?"""
    relevant = conditions_for_category(category, decisions)
    total = len(relevant)
    if total == 0:
        return ScoreDecision(category=category, support_score=0.0, confidence=0.0, band=ScoreBand.NONE,
                             explanation="No conditions were found for this category.")
    passed = sum(d.outcome == TruthValue.TRUE for d in relevant)
    failed = sum(d.outcome == TruthValue.FALSE for d in relevant)
    known = passed + failed
    support = passed / total
    confidence = known / total
    if failed:
        band = ScoreBand.WEAK if passed else ScoreBand.NONE
    elif support == 1.0:
        band = ScoreBand.STRONG
    elif support >= 0.5:
        band = ScoreBand.MODERATE
    else:
        band = ScoreBand.WEAK
    return ScoreDecision(
        category=category,
        support_score=round(support, 3),
        confidence=round(confidence, 3),
        band=band,
        explanation=f"{passed} of {total} conditions met, {failed} not met, {total - known} unknown.",
    )


# ---------------------------------------------------------------- Choice model
_STATUS_RANK = {CategoryStatus.QUALIFIES: 0, CategoryStatus.UNDETERMINED: 1, CategoryStatus.EXCLUDED: 2}


def _match_category(name: str | None, options: Sequence[str]) -> str | None:
    if not name:
        return None
    wanted = name.strip().lower()
    for option in options:
        if option.strip().lower() == wanted:
            return option
    for option in options:  # tolerate "merit" vs "Merit Scholarship"
        o = option.strip().lower()
        if wanted in o or o in wanted:
            return option
    return None


def select_category(
    categories: Sequence[PolicyCategory],
    decisions: Sequence[BooleanDecision],
    requested: str | None = None,
) -> ChoiceDecision:
    """Choice decision: which policy category applies to the user?

    If the user asked about a specific category, that category is selected and its
    status reported. Otherwise the best-ranked category is chosen: QUALIFIES beats
    UNDETERMINED beats EXCLUDED; ties are broken by most conditions passed.
    """
    options = [c.name for c in categories]
    evaluations = [evaluate_category(name, decisions) for name in options]
    if not options:
        return ChoiceDecision(question="Which policy category applies?", options=[], selected=None,
                              evaluations=[], rationale="The policy defines no categories.")
    matched = _match_category(requested, options)
    if requested and not matched:
        # Never silently answer about a different category than the one asked about.
        return ChoiceDecision(
            question="Which policy category applies?",
            options=options,
            selected=None,
            evaluations=evaluations,
            rationale=f"The documents do not define the requested category '{requested}'.",
            requested_category_not_defined=True,
        )
    if matched:
        evaluation = next(e for e in evaluations if e.category == matched)
        return ChoiceDecision(
            question="Which policy category applies?",
            options=options,
            selected=matched,
            evaluations=evaluations,
            rationale=f"The user asked about '{matched}' (status: {evaluation.status}).",
        )
    ranked = sorted(evaluations, key=lambda e: (_STATUS_RANK[e.status], -len(e.passed), len(e.unknown)))
    best = ranked[0]
    selected = best.category if best.status != CategoryStatus.EXCLUDED else None
    rationale = (
        f"'{best.category}' ranks highest ({best.status}, {len(best.passed)} conditions met)."
        if selected
        else "Every category is excluded by at least one unmet condition."
    )
    return ChoiceDecision(question="Which policy category applies?", options=options, selected=selected,
                          evaluations=evaluations, rationale=rationale)


# ---------------------------------------------------------------- Classification model
def classify_evidence(
    chunks: Sequence,  # Sequence[RetrievedChunk]; kept duck-typed to avoid importing the RAG layer
    *,
    min_vector_score: float,
    min_keyword_coverage: float,
) -> EvidenceClassification:
    """Classification decision: is the retrieved knowledge sufficient to answer?

    SUFFICIENT - at least one chunk is strongly relevant (semantic match with some
                 lexical overlap, or high lexical coverage of the question).
    WEAK       - only borderline chunks; the LLM must confirm answerability.
    NONE       - nothing relevant; answer "not found" without calling the LLM.
    """
    if not chunks:
        return EvidenceClassification(label=EvidenceLabel.NONE, top_vector_score=0.0,
                                      top_keyword_coverage=0.0, relevant_chunk_ids=[])
    strong, weak = [], []
    for c in chunks:
        if (c.vector_score >= min_vector_score and c.keyword_coverage >= 0.2) or (
            c.keyword_coverage >= min_keyword_coverage
        ):
            strong.append(c.chunk_id)
        elif c.vector_score >= 0.8 * min_vector_score or c.keyword_coverage >= 0.25:
            weak.append(c.chunk_id)
    label = EvidenceLabel.SUFFICIENT if strong else EvidenceLabel.WEAK if weak else EvidenceLabel.NONE
    return EvidenceClassification(
        label=label,
        top_vector_score=max(c.vector_score for c in chunks),
        top_keyword_coverage=max(c.keyword_coverage for c in chunks),
        relevant_chunk_ids=strong + weak,
    )
