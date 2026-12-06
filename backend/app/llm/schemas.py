"""Structured outputs of the LLM tasks."""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.decision_engine.schemas import UserFact


class QuestionType(StrEnum):
    DIRECT_INFORMATION = "direct_information"
    POLICY = "policy"
    PROCEDURAL = "procedural"
    ELIGIBILITY_DECISION = "eligibility_decision"
    COMPARISON = "comparison"
    OUT_OF_SCOPE = "out_of_scope"


class QuestionAnalysis(BaseModel):
    question_type: QuestionType
    requires_decision: bool = Field(
        description="True when the user asks whether a rule/policy outcome applies to THEIR situation "
        "(eligibility, entitlement, approval, qualification) and states facts about themselves"
    )
    decision_subject: str | None = Field(
        default=None, description="What is being decided, e.g. 'Merit Scholarship eligibility'"
    )
    target_category: str | None = Field(
        default=None, description="The specific policy option the user asks about, if any, e.g. 'Merit Scholarship'"
    )
    sub_questions: list[str] = Field(
        default_factory=list,
        description="Independent sub-questions the question decomposes into (1-5)",
    )
    search_queries: list[str] = Field(
        default_factory=list, description="Up to 4 short search queries to find supporting passages"
    )


class FactExtraction(BaseModel):
    facts: list[UserFact] = Field(default_factory=list)


class GeneratedAnswer(BaseModel):
    answerable: bool = Field(description="False if the context does not contain the information needed")
    answer: str
    used_sources: list[str] = Field(
        default_factory=list, description="Context labels (e.g. 'S1') actually used for the answer"
    )
