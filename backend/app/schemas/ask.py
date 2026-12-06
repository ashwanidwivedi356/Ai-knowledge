from pydantic import BaseModel, Field, field_validator


class AskRequest(BaseModel):
    token: str = Field(min_length=1, max_length=100, description="Public assistant token from the assistant URL")
    question: str = Field(description="The visitor's natural-language question")

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Please enter a question.")
        return value


class Reference(BaseModel):
    document_name: str
    page_number: int
    citation: str = Field(description="e.g. 'Scholarship_Rules.pdf — Page 4'")
    snippet: str


class ConditionResult(BaseModel):
    id: str
    category: str | None
    requirement: str
    user_value: float | int | str | bool | None
    outcome: str
    explanation: str
    source: str | None = Field(description="Citation of the passage that states the condition")


class CategoryScore(BaseModel):
    category: str
    support_score: float
    confidence: float
    band: str


class ChoiceResult(BaseModel):
    options: list[str]
    selected: str | None
    rationale: str


class DecisionResult(BaseModel):
    verdict: str
    target_category: str | None
    summary: str
    conditions: list[ConditionResult]
    choice: ChoiceResult | None
    scores: list[CategoryScore]
    missing_information: list[str]
    requires_human_review: bool
    parallel_tasks: int


class PipelineStep(BaseModel):
    step: str
    component: str = Field(description="llm | system1 | retrieval | application")
    duration_ms: float
    detail: str = ""


class AskResponse(BaseModel):
    question_id: str
    status: str = Field(description="answered | no_answer | needs_review")
    answer: str
    question_type: str | None
    references: list[Reference]
    decision: DecisionResult | None = None
    pipeline: list[PipelineStep]
    degraded: bool = Field(default=False, description="True if an LLM step failed and a fallback was used")


class PublicAssistantInfo(BaseModel):
    name: str
    organization_name: str
    welcome_message: str
