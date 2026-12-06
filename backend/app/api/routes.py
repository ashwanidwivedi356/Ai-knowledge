"""All HTTP endpoints. Admin endpoints depend on AuthUser; public ones on an assistant token."""

import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from sqlalchemy import text

from app.api.deps import AppSettings, AuthUser, DbSession, Documents
from app.core.errors import AppError, ValidationFailed
from app.llm.base import LanguageModel
from app.llm.provider import build_language_model
from app.rag.embeddings import Embedder, get_embedder
from app.schemas.ask import AskRequest, AskResponse, PublicAssistantInfo
from app.schemas.common import (
    AnalyticsOverview,
    AssistantOut,
    AssistantUpdate,
    DocumentListResponse,
    DocumentOut,
    KnowledgeBaseLimits,
    LoginRequest,
    MeResponse,
    OrganizationOut,
    OrganizationUpdate,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.services import analytics_service, assistant_service, auth_service
from app.services.ask_service import AskPipeline

router = APIRouter(prefix="/api")


# ============================================================================ health
@router.get("/health", tags=["health"])
def health(db: DbSession, settings: AppSettings) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "llm_provider": settings.llm_provider, "embedding_model": get_embedder().model_name}


# ============================================================================ auth
def _token_response(user, org) -> TokenResponse:
    token, _, expires_at = auth_service.issue_token(user)
    return TokenResponse(access_token=token, expires_at=expires_at, user=UserOut.model_validate(user),
                         organization=OrganizationOut.model_validate(org))


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, tags=["auth"])
def register(data: RegisterRequest, db: DbSession) -> TokenResponse:
    user, org = auth_service.register_organization(db, data)
    return _token_response(user, org)


@router.post("/auth/login", response_model=TokenResponse, tags=["auth"])
def login(data: LoginRequest, db: DbSession) -> TokenResponse:
    user = auth_service.authenticate(db, data)
    return _token_response(user, user.organization)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"])
def logout(current: AuthUser, db: DbSession) -> Response:
    auth_service.revoke_token(db, current.jti, current.expires_at)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/auth/me", response_model=MeResponse, tags=["auth"])
def me(current: AuthUser) -> MeResponse:
    return MeResponse(user=UserOut.model_validate(current.user),
                      organization=OrganizationOut.model_validate(current.organization))


# ============================================================================ organization
@router.get("/organization", response_model=OrganizationOut, tags=["organization"])
def get_organization(current: AuthUser) -> OrganizationOut:
    return OrganizationOut.model_validate(current.organization)


@router.patch("/organization", response_model=OrganizationOut, tags=["organization"])
def update_organization(data: OrganizationUpdate, current: AuthUser, db: DbSession) -> OrganizationOut:
    current.organization.name = data.name.strip()
    db.commit()
    return OrganizationOut.model_validate(current.organization)


# ============================================================================ documents
async def _read_upload(file: UploadFile, settings) -> bytes:
    # Read at most limit+1 bytes so an oversized upload is rejected without buffering all of it.
    data = await file.read(settings.max_pdf_size_bytes + 1)
    if len(data) > settings.max_pdf_size_bytes:
        raise AppError(f"'{file.filename}' is larger than the {settings.max_pdf_size_mb} MB limit per PDF.",
                       code="file_too_large", status_code=413)
    return data


@router.get("/documents", response_model=DocumentListResponse, tags=["documents"])
def list_documents(current: AuthUser, docs: Documents, settings: AppSettings) -> DocumentListResponse:
    items = docs.list(current.organization_id)
    return DocumentListResponse(
        documents=[DocumentOut.model_validate(d) for d in items],
        limits=KnowledgeBaseLimits(max_documents=settings.max_documents_per_org,
                                   max_pages_per_pdf=settings.max_pages_per_pdf,
                                   max_pdf_size_mb=settings.max_pdf_size_mb),
        document_count=len(items),
        remaining_slots=max(0, settings.max_documents_per_org - len(items)),
        current_embedding_model=docs.embedder.model_name,
        stale_documents=docs.stale_count(current.organization_id),
    )


@router.post("/documents/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED,
             tags=["documents"])
async def upload_document(current: AuthUser, docs: Documents, settings: AppSettings,
                          file: Annotated[UploadFile, File(description="PDF file")]) -> DocumentOut:
    data = await _read_upload(file, settings)
    doc = await docs.upload(current.organization_id, file.filename, data)
    return DocumentOut.model_validate(doc)


@router.put("/documents/{document_id}", response_model=DocumentOut, tags=["documents"])
async def replace_document(document_id: str, current: AuthUser, docs: Documents, settings: AppSettings,
                           file: Annotated[UploadFile, File(description="Replacement PDF")]) -> DocumentOut:
    data = await _read_upload(file, settings)
    doc = await docs.upload(current.organization_id, file.filename, data, replace_document_id=document_id)
    return DocumentOut.model_validate(doc)


@router.get("/documents/{document_id}", response_model=DocumentOut, tags=["documents"])
def get_document(document_id: str, current: AuthUser, docs: Documents) -> DocumentOut:
    return DocumentOut.model_validate(docs.get(current.organization_id, document_id))


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["documents"])
def delete_document(document_id: str, current: AuthUser, docs: Documents) -> Response:
    docs.delete(current.organization_id, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents/reindex", tags=["documents"])
async def reindex_documents(current: AuthUser, docs: Documents) -> dict:
    return {"reindexed_documents": await docs.reindex(current.organization_id)}


# ============================================================================ assistant (admin)
@router.get("/assistant", response_model=AssistantOut, tags=["assistant"])
def get_assistant(current: AuthUser, db: DbSession) -> AssistantOut:
    return assistant_service.to_out(assistant_service.get_for_org(db, current.organization_id))


@router.patch("/assistant", response_model=AssistantOut, tags=["assistant"])
def update_assistant(data: AssistantUpdate, current: AuthUser, db: DbSession) -> AssistantOut:
    assistant = assistant_service.get_for_org(db, current.organization_id)
    return assistant_service.to_out(assistant_service.update(db, assistant, data))


@router.post("/assistant/regenerate-token", response_model=AssistantOut, tags=["assistant"])
def regenerate_assistant_token(current: AuthUser, db: DbSession) -> AssistantOut:
    assistant = assistant_service.get_for_org(db, current.organization_id)
    return assistant_service.to_out(assistant_service.regenerate_token(db, assistant))


@router.get("/assistant/embed-code", tags=["assistant"])
def embed_code(current: AuthUser, db: DbSession) -> dict:
    out = assistant_service.to_out(assistant_service.get_for_org(db, current.organization_id))
    return {"assistant_url": out.assistant_url, "iframe": out.embed_code, "script": out.script_embed_code}


# ============================================================================ analytics
@router.get("/analytics/overview", response_model=AnalyticsOverview, tags=["analytics"])
def analytics_overview(current: AuthUser, db: DbSession) -> AnalyticsOverview:
    return analytics_service.overview(db, current.organization_id)


# ============================================================================ public assistant
class _RateLimiter:
    """Small in-memory sliding-window limiter (per token + client IP). Single-process only."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= limit:
            raise AppError("Too many questions in a short time. Please wait a minute and try again.",
                           code="rate_limited", status_code=status.HTTP_429_TOO_MANY_REQUESTS)
        hits.append(now)


rate_limiter = _RateLimiter()


@router.get("/public/assistant/{token}", response_model=PublicAssistantInfo, tags=["public"])
def public_assistant_info(token: str, db: DbSession) -> PublicAssistantInfo:
    assistant = assistant_service.resolve_public_token(db, token)
    return PublicAssistantInfo(name=assistant.name, organization_name=assistant.organization.name,
                               welcome_message=assistant.welcome_message)


@router.post("/ask", response_model=AskResponse, tags=["public"])
async def ask(
    data: AskRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    embedder: Annotated[Embedder, Depends(get_embedder)],
    language_model: Annotated[LanguageModel, Depends(build_language_model)],
) -> AskResponse:
    assistant = assistant_service.resolve_public_token(db, data.token)  # 1. validate token -> tenant
    if len(data.question) > settings.max_question_chars:
        raise ValidationFailed(f"Please keep questions under {settings.max_question_chars} characters.",
                               code="question_too_long")
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"{assistant.id}:{client_ip}", settings.ask_rate_limit_per_minute)
    pipeline = AskPipeline(db, embedder, language_model)
    return await pipeline.ask(assistant, data.question)
