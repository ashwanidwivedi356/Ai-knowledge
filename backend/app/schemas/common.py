from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------ auth
class RegisterRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    full_name: str = Field(default="", max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72, description="8-72 characters")

    @field_validator("organization_name", "full_name")
    @classmethod
    def strip(cls, value: str) -> str:
        return value.strip()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class OrganizationOut(ORMModel):
    id: str
    name: str
    created_at: datetime


class UserOut(ORMModel):
    id: str
    email: str
    full_name: str


class MeResponse(BaseModel):
    user: UserOut
    organization: OrganizationOut


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut
    organization: OrganizationOut


class OrganizationUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=200)


# ------------------------------------------------------------------ documents
class DocumentOut(ORMModel):
    id: str
    filename: str
    size_bytes: int
    page_count: int
    chunk_count: int
    status: str
    error_message: str | None
    embedding_model: str
    created_at: datetime
    updated_at: datetime


class KnowledgeBaseLimits(BaseModel):
    max_documents: int
    max_pages_per_pdf: int
    max_pdf_size_mb: int


class DocumentListResponse(BaseModel):
    documents: list[DocumentOut]
    limits: KnowledgeBaseLimits
    document_count: int
    remaining_slots: int
    current_embedding_model: str
    stale_documents: int = Field(description="Documents indexed with a different embedding model")


# ------------------------------------------------------------------ assistant
class AssistantOut(BaseModel):
    id: str
    name: str
    welcome_message: str
    token: str
    is_active: bool
    token_created_at: datetime
    assistant_url: str
    embed_code: str
    script_embed_code: str


class AssistantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    welcome_message: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None


# ------------------------------------------------------------------ analytics
class RecentQuestion(BaseModel):
    id: str
    question: str
    status: str
    question_type: str | None
    verdict: str | None
    latency_ms: int
    created_at: datetime


class AnalyticsOverview(BaseModel):
    total_questions: int
    answered: int
    no_answer: int
    needs_review: int
    errors: int
    decisions_executed: int
    by_question_type: dict[str, int]
    document_count: int
    recent_questions: list[RecentQuestion]
