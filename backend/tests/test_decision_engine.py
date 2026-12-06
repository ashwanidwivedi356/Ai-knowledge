"""Unit tests for the System 1 decision models and the aggregation logic (no mocks)."""

import asyncio
import time

import pytest

from app.decision_engine import executor
from app.decision_engine.aggregator import combine_decisions
from app.decision_engine.executor import DecisionEngine
from app.decision_engine.models import classify_evidence, evaluate_condition, score_category, select_category
from app.decision_engine.schemas import (
    EvidenceLabel,
    Operator,
    PolicyCategory,
    PolicyCondition,
    PolicySpec,
    ScoreBand,
    TruthValue,
    UserFact,
    ValueType,
    Verdict,
)


def cond(cid, attribute, op, value, vtype=ValueType.NUMBER, category="Merit Scholarship"):
    return PolicyCondition(id=cid, category=category, attribute=attribute, description=f"{attribute} {op} {value}",
                           operator=op, value=value, value_type=vtype, source="S1", source_quote="q")


def fact(attribute, value, vtype=ValueType.NUMBER):
    return {attribute: UserFact(attribute=attribute, value=value, value_type=vtype)}


MERIT = PolicySpec(
    subject="Merit Scholarship eligibility",
    categories=[PolicyCategory(name="Merit Scholarship"), PolicyCategory(name="Need-Based Scholarship")],
    conditions=[
        cond("c1", "year_of_study", Operator.GTE, 2),
        cond("c2", "cgpa", Operator.GTE, 8.0),
        cond("c3", "has_other_scholarship", Operator.IS_FALSE, None, ValueType.BOOLEAN),
        cond("c4", "family_income", Operator.LTE, 600000, category="Need-Based Scholarship"),
        cond("c5", "cgpa", Operator.GTE, 6.5, category="Need-Based Scholarship"),
    ],
)


# ------------------------------------------------------------------ Boolean model
@pytest.mark.parametrize("op,target,user,expected", [
    (Operator.GTE, 8.0, 8.5, TruthValue.TRUE),
    (Operator.GTE, 8.0, 8.0, TruthValue.TRUE),
    (Operator.GTE, 8.0, 7.9, TruthValue.FALSE),
    (Operator.LTE, 600000, "INR 4,50,000", TruthValue.TRUE),
    (Operator.LT, 5, 5, TruthValue.FALSE),
    (Operator.GT, 5, "6 months", TruthValue.TRUE),
    (Operator.EQ, 2, 2, TruthValue.TRUE),
    (Operator.NEQ, 2, 3, TruthValue.TRUE),
])
def test_boolean_numeric_operators(op, target, user, expected):
    decision = evaluate_condition(cond("c", "x", op, target), fact("x", user))
    assert decision.outcome == expected


def test_boolean_text_and_membership():
    c = cond("c", "employment_type", Operator.EQ, "Full-Time", ValueType.TEXT)
    assert evaluate_condition(c, fact("employment_type", "full-time", ValueType.TEXT)).outcome == TruthValue.TRUE
    c = cond("c", "role", Operator.NOT_IN, ["facilities", "lab operations"], ValueType.TEXT)
    assert evaluate_condition(c, fact("role", "Engineering", ValueType.TEXT)).outcome == TruthValue.TRUE
    assert evaluate_condition(c, fact("role", "Facilities", ValueType.TEXT)).outcome == TruthValue.FALSE


def test_boolean_flags():
    c = cond("c", "has_other_scholarship", Operator.IS_FALSE, None, ValueType.BOOLEAN)
    assert evaluate_condition(c, fact("has_other_scholarship", True, ValueType.BOOLEAN)).outcome == TruthValue.FALSE
    assert evaluate_condition(c, fact("has_other_scholarship", "no", ValueType.BOOLEAN)).outcome == TruthValue.TRUE


def test_missing_information_is_unknown_never_guessed():
    c = cond("c", "cgpa", Operator.GTE, 8.0)
    assert evaluate_condition(c, {}).outcome == TruthValue.UNKNOWN
    assert evaluate_condition(c, fact("cgpa", None)).outcome == TruthValue.UNKNOWN
    assert evaluate_condition(c, fact("cgpa", "excellent")).outcome == TruthValue.UNKNOWN


# ------------------------------------------------------------------ Score model
def test_score_bands():
    booleans = [evaluate_condition(c, {**fact("year_of_study", 2), **fact("cgpa", 9)}) for c in MERIT.conditions]
    score = score_category("Merit Scholarship", booleans)
    assert score.support_score == pytest.approx(2 / 3, abs=0.01)
    assert score.confidence == pytest.approx(2 / 3, abs=0.01)
    assert score.band == ScoreBand.MODERATE


# ------------------------------------------------------------------ Choice model
def test_choice_respects_requested_category():
    booleans = [evaluate_condition(c, fact("cgpa", 7)) for c in MERIT.conditions]
    choice = select_category(MERIT.categories, booleans, requested="merit")
    assert choice.selected == "Merit Scholarship"


def test_choice_picks_best_category_when_none_requested():
    facts = {**fact("year_of_study", 1), **fact("cgpa", 7.0), **fact("family_income", 300000),
             **fact("has_other_scholarship", False, ValueType.BOOLEAN)}
    booleans = [evaluate_condition(c, facts) for c in MERIT.conditions]
    choice = select_category(MERIT.categories, booleans)
    assert choice.selected == "Need-Based Scholarship"  # Merit fails on year and CGPA


def test_choice_flags_undefined_category():
    choice = select_category(MERIT.categories, [], requested="Arts Scholarship")
    assert choice.selected is None and choice.requested_category_not_defined


# ------------------------------------------------------------------ Classification model
class _Chunk:
    def __init__(self, cid, vec, cov):
        self.chunk_id, self.vector_score, self.keyword_coverage = cid, vec, cov


def test_evidence_classification():
    kw = dict(min_vector_score=0.3, min_keyword_coverage=0.5)
    assert classify_evidence([], **kw).label == EvidenceLabel.NONE
    assert classify_evidence([_Chunk("a", 0.05, 0.1)], **kw).label == EvidenceLabel.NONE
    assert classify_evidence([_Chunk("a", 0.25, 0.1)], **kw).label == EvidenceLabel.WEAK
    assert classify_evidence([_Chunk("a", 0.45, 0.3)], **kw).label == EvidenceLabel.SUFFICIENT


# ------------------------------------------------------------------ aggregation (application logic)
def test_aggregation_false_outranks_unknown():
    facts = {**fact("year_of_study", 2), **fact("cgpa", 8.5), **fact("has_other_scholarship", True, ValueType.BOOLEAN)}
    combined = asyncio.run(DecisionEngine().run(MERIT, list(facts.values()), "Merit Scholarship"))
    assert combined.verdict == Verdict.NOT_ELIGIBLE
    assert combined.failed_conditions and len(combined.passed_conditions) == 2


def test_aggregation_all_true_is_eligible():
    facts = [UserFact(attribute="year_of_study", value=3), UserFact(attribute="cgpa", value=9.0),
             UserFact(attribute="has_other_scholarship", value=False, value_type=ValueType.BOOLEAN)]
    combined = asyncio.run(DecisionEngine().run(MERIT, facts, "Merit Scholarship"))
    assert combined.verdict == Verdict.ELIGIBLE
    assert not combined.requires_human_review


def test_aggregation_missing_info_needs_review():
    combined = asyncio.run(DecisionEngine().run(MERIT, [UserFact(attribute="cgpa", value=9.0)], "Merit Scholarship"))
    assert combined.verdict == Verdict.INSUFFICIENT_INFORMATION
    assert combined.requires_human_review
    assert "year of study" in combined.missing_information


def test_aggregation_undefined_category():
    booleans = []
    choice = select_category(MERIT.categories, booleans, requested="Arts Scholarship")
    combined = combine_decisions(subject="x", booleans=booleans, choice=choice, scores=[])
    assert combined.verdict == Verdict.NO_APPLICABLE_POLICY


# ------------------------------------------------------------------ parallelism + failure isolation
def test_boolean_decisions_run_in_parallel(monkeypatch):
    real = executor.evaluate_condition

    def slow(condition, facts):
        time.sleep(0.3)  # simulate a slow decision model (e.g. a remote rules service)
        return real(condition, facts)

    monkeypatch.setattr(executor, "evaluate_condition", slow)
    started = time.perf_counter()
    combined = asyncio.run(DecisionEngine().run(MERIT, [], "Merit Scholarship"))
    elapsed = time.perf_counter() - started
    assert len(combined.boolean_decisions) == 5
    assert elapsed < 0.3 * 5 * 0.6, f"decisions appear sequential ({elapsed:.2f}s)"


def test_one_failing_decision_is_isolated(monkeypatch):
    real = executor.evaluate_condition

    def flaky(condition, facts):
        if condition.id == "c2":
            raise RuntimeError("model crashed")
        return real(condition, facts)

    monkeypatch.setattr(executor, "evaluate_condition", flaky)
    facts = [UserFact(attribute="year_of_study", value=3),
             UserFact(attribute="has_other_scholarship", value=False, value_type=ValueType.BOOLEAN)]
    combined = asyncio.run(DecisionEngine().run(MERIT, facts, "Merit Scholarship"))
    outcomes = {d.condition_id: d.outcome for d in combined.boolean_decisions}
    assert outcomes["c2"] == TruthValue.ERROR
    assert outcomes["c1"] == TruthValue.TRUE
    assert combined.verdict == Verdict.INSUFFICIENT_INFORMATION and combined.requires_human_review
