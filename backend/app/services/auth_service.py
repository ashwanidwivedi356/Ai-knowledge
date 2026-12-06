from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import AuthenticationError, ConflictError
from app.core.security import create_access_token, generate_assistant_token, hash_password, verify_password
from app.models import Assistant, Organization, RevokedToken, User
from app.schemas.common import LoginRequest, RegisterRequest

# Compared against when the email is unknown, so login timing does not reveal which emails exist.
_DUMMY_HASH = hash_password("timing-equaliser-password")


def register_organization(db: Session, data: RegisterRequest) -> tuple[User, Organization]:
    email = data.email.lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise ConflictError("An account with this email already exists. Please log in instead.",
                            code="email_taken")
    org = Organization(name=data.organization_name)
    user = User(organization=org, email=email, full_name=data.full_name, password_hash=hash_password(data.password))
    # Every organization gets its assistant (and public token) at registration time.
    assistant = Assistant(organization=org, name=f"{data.organization_name} Assistant",
                          welcome_message=f"Hi! Ask me anything about {data.organization_name}'s documents.",
                          token=generate_assistant_token())
    db.add_all([org, user, assistant])
    db.commit()
    return user, org


def authenticate(db: Session, data: LoginRequest) -> User:
    user = db.scalar(select(User).where(func.lower(User.email) == data.email.lower()))
    if user is None:
        verify_password(data.password, _DUMMY_HASH)
        raise AuthenticationError("Invalid email or password.", code="invalid_credentials")
    if not verify_password(data.password, user.password_hash):
        raise AuthenticationError("Invalid email or password.", code="invalid_credentials")
    return user


def issue_token(user: User):
    return create_access_token(user.id, user.organization_id)


def revoke_token(db: Session, jti: str, expires_at: datetime) -> None:
    if db.get(RevokedToken, jti) is None:
        db.add(RevokedToken(jti=jti, expires_at=expires_at))
    # Housekeeping: revoked tokens are only needed until they would have expired anyway.
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < datetime.now(UTC)))
    db.commit()


def is_revoked(db: Session, jti: str) -> bool:
    return db.get(RevokedToken, jti) is not None
