from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.assistant import Assistant
    from app.models.document import Document
    from app.models.user import User


class Organization(IdMixin, TimestampMixin, Base):
    """The tenant. Everything else hangs off an organization."""

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    users: Mapped[list["User"]] = relationship(back_populates="organization", cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    assistant: Mapped["Assistant | None"] = relationship(
        back_populates="organization", cascade="all, delete-orphan", uselist=False
    )
