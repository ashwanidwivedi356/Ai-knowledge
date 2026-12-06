"""Request dependencies: authentication and tenant scoping.

The organization for an administrative request is ALWAYS taken from the authenticated
user's database row, never from a request parameter. Public requests are mapped to an
organization only through a server-side assistant-token lookup.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AuthenticationError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Organization, User
from app.rag.embeddings import Embedder, get_embedder
from app.services import auth_service
from app.services.document_service import DocumentService

_bearer = HTTPBearer(auto_error=False, description="Dashboard JWT from /api/auth/login")

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@dataclass
class CurrentUser:
    user: User
    organization: Organization
    jti: str
    expires_at: datetime

    @property
    def organization_id(self) -> str:
        return self.organization.id


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Please log in to continue.", code="not_authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Your session has expired. Please log in again.", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        # Includes assistant tokens: they are not JWTs and can never open the dashboard.
        raise AuthenticationError("Invalid authentication token.", code="invalid_token") from exc
    if auth_service.is_revoked(db, payload["jti"]):
        raise AuthenticationError("You have been logged out. Please log in again.", code="token_revoked")
    user = db.get(User, payload["sub"])
    if user is None:
        raise AuthenticationError("Account not found.", code="invalid_token")
    return CurrentUser(user=user, organization=user.organization, jti=payload["jti"],
                       expires_at=datetime.fromtimestamp(payload["exp"], UTC))


AuthUser = Annotated[CurrentUser, Depends(get_current_user)]


def get_document_service(db: DbSession, settings: AppSettings,
                         embedder: Annotated[Embedder, Depends(get_embedder)]) -> DocumentService:
    return DocumentService(db, settings, embedder)


Documents = Annotated[DocumentService, Depends(get_document_service)]
