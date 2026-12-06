from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin, utcnow

if TYPE_CHECKING:
    from app.models.organization import Organization


class Assistant(IdMixin, TimestampMixin, Base):
    """One public assistant per organization, addressed by an opaque token."""

    __tablename__ = "assistants"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    welcome_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Public identifier embedded in the assistant URL. It is random and grants only
    # the right to ask questions; it is NOT a credential for the dashboard.
    token: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    token_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    organization: Mapped["Organization"] = relationship(back_populates="assistant")
