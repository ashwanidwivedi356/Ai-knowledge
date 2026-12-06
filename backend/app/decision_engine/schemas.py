"""Typed inputs and outputs of the decision engine."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

Scalar = float | int | str | bool


# --------------------------------------------------------------------------- inputs
class Operator(StrEnum):
    EQ = "eq"
    NEQ = "neq"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    IN = "in"
    NOT_IN = "not_in"
    IS_TRUE = "is_true"
    IS_FALSE = "is_false"


class ValueType(StrEnum):
    NUMBER = "number"
    TEXT = "text"
    BOOLEAN = "boolean"


class PolicyCategory(BaseModel):
    name: str = Field(description="Name of an option/category defined by the policy, e.g. 'Merit Scholarship'")
    description: str = ""
    source: str | None = Field(default=None, description="Context label (e.g. 'S2') the category comes from")


class PolicyCondition(BaseModel):
    """One machine-checkable condition stated in the organization's documents."""

    id: str = Field(description="Short unique id, e.g. 'c1'")
    category: str | None = Field(
        default=None, description="Category this condition belongs to; null if it applies to all categories"
    )
    attribute: str = Field(description="snake_case name of the user attribute being tested, e.g. 'cgpa'")
    attribute_description: str = Field(default="", description="What the attribute means, with units/scale")
    description: str = Field(description="Human-readable condition, e.g. 'Minimum CGPA of 8.0'")
    operator: Operator
    value: Scalar | list[Scalar] | None = None
    value_type: ValueType
    source: str = Field(description="Context label (e.g. 'S2') of the passage that states this condition")
    source_quote: str = Field(description="Short verbatim quote from that passage")


class PolicySpec(BaseModel):
    subject: str = ""
    categories: list[PolicyCategory] = Field(default_factory=list)
    conditions: list[PolicyCondition] = Field(default_factory=list)


class UserFact(BaseModel):
    attribute: str
    value: Scalar | None = None
    value_type: ValueType = ValueType.TEXT
    evidence: str = Field(default="", description="The words in the question that state this fact")


# --------------------------------------------------------------------------- outputs
class TruthValue(StrEnum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"
    ERROR = "ERROR"


class BooleanDecision(BaseModel):
    decision_type: Literal["boolean"] = "boolean"
    condition_id: str
    category: str | None
    question: str
    attribute: str
    user_value: Scalar | None
    requirement: str
    outcome: TruthValue
    explanation: str
    source: str
    duration_ms: float = 0.0


class CategoryStatus(StrEnum):
    QUALIFIES = "QUALIFIES"
    EXCLUDED = "EXCLUDED"
    UNDETERMINED = "UNDETERMINED"


class CategoryEvaluation(BaseModel):
    category: str
    status: CategoryStatus
    passed: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)
    unknown: list[str] = Field(default_factory=list)


class ChoiceDecision(BaseModel):
    decision_type: Literal["choice"] = "choice"
    question: str
    options: list[str]
    selected: str | None
    evaluations: list[CategoryEvaluation]
    rationale: str
    requested_category_not_defined: bool = False


class ScoreBand(StrEnum):
    STRONG = "STRONG"
    MODERATE = "MODERATE"
    WEAK = "WEAK"
    NONE = "NONE"


class ScoreDecision(BaseModel):
    decision_type: Literal["score"] = "score"
    category: str
    support_score: float = Field(ge=0.0, le=1.0, description="Share of conditions the user satisfies")
    confidence: float = Field(ge=0.0, le=1.0, description="Share of conditions that could be evaluated")
    band: ScoreBand
    explanation: str


class EvidenceLabel(StrEnum):
    SUFFICIENT = "SUFFICIENT"
    WEAK = "WEAK"
    NONE = "NONE"


class EvidenceClassification(BaseModel):
    decision_type: Literal["classification"] = "classification"
    label: EvidenceLabel
    top_vector_score: float
    top_keyword_coverage: float
    relevant_chunk_ids: list[str]


class Verdict(StrEnum):
    ELIGIBLE = "ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    NO_APPLICABLE_POLICY = "NO_APPLICABLE_POLICY"


class CombinedDecision(BaseModel):
    """Result of application-level aggregation of all individual decisions."""

    subject: str
    target_category: str | None
    verdict: Verdict
    boolean_decisions: list[BooleanDecision]
    choice: ChoiceDecision | None
    scores: list[ScoreDecision]
    passed_conditions: list[str]
    failed_conditions: list[str]
    missing_information: list[str]
    requires_human_review: bool
    summary: str
    parallel_tasks: int = 0
    engine_duration_ms: float = 0.0
