import html
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.errors import InvalidAssistantTokenError, NotFoundError
from app.core.security import generate_assistant_token
from app.models.assistant import Assistant
from app.schemas.common import AssistantOut, AssistantUpdate


def get_for_org(db: Session, organization_id: str) -> Assistant:
    assistant = db.scalar(select(Assistant).where(Assistant.organization_id == organization_id))
    if assistant is None:
        raise NotFoundError("Assistant not found.")
    return assistant


def resolve_public_token(db: Session, token: str) -> Assistant:
    """Server-side token validation: the only way a public request is mapped to a tenant."""
    token = (token or "").strip()
    assistant = None
    if token and len(token) <= 100:
        assistant = db.scalar(select(Assistant).options(joinedload(Assistant.organization))
                              .where(Assistant.token == token))
    if assistant is None or not assistant.is_active:
        raise InvalidAssistantTokenError(
            "This assistant link is invalid or has been deactivated. Please ask the organization for a new link.")
    return assistant


def regenerate_token(db: Session, assistant: Assistant) -> Assistant:
    """Issue a new token. The old one stops working immediately (it no longer exists in the DB)."""
    assistant.token = generate_assistant_token()
    assistant.token_created_at = datetime.now(UTC)
    db.commit()
    return assistant


def update(db: Session, assistant: Assistant, data: AssistantUpdate) -> Assistant:
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(assistant, field, value)
    db.commit()
    return assistant


def to_out(assistant: Assistant) -> AssistantOut:
    settings = get_settings()
    base = settings.frontend_url.rstrip("/")
    url = f"{base}/assistant/{assistant.token}"
    title = html.escape(assistant.name, quote=True)
    embed = (f'<iframe\n  src="{url}"\n  title="{title}"\n  width="400"\n  height="600"\n'
             f'  style="border:0;border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.12)"\n'
             f'  allow="clipboard-write"\n></iframe>')
    script = f'<script src="{base}/widget.js" data-assistant-token="{assistant.token}" async></script>'
    return AssistantOut(id=assistant.id, name=assistant.name, welcome_message=assistant.welcome_message,
                        token=assistant.token, is_active=assistant.is_active,
                        token_created_at=assistant.token_created_at, assistant_url=url, embed_code=embed,
                        script_embed_code=script)
