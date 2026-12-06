from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, utcnow


class QuestionStatus:
    ANSWERED = "answered"
    NO_ANSWER = "no_answer"
    NEEDS_REVIEW = "needs_review"
    ERROR = "error"


class QuestionLog(IdMixin, Base):
    """One row per visitor question; drives usage analytics."""

    __tablename__ = "question_logs"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    assistant_id: Mapped[str | None] = mapped_column(
        ForeignKey("assistants.id", ondelete="SET NULL"), nullable=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    question_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(40), nullable=True)
    citations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    decisions: Mapped[list["DecisionExecutionLog"]] = relationship(
        back_populates="question_log", cascade="all, delete-orphan", passive_deletes=True
    )


class DecisionExecutionLog(IdMixin, Base):
    """Audit trail of every System 1 decision executed for a question."""

    __tablename__ = "decision_execution_logs"

    question_log_id: Mapped[str] = mapped_column(
        ForeignKey("question_logs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    decision_type: Mapped[str] = mapped_column(String(20), nullable=False)
    decision_name: Mapped[str] = mapped_column(String(200), nullable=False)
    inputs: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    output: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    question_log: Mapped["QuestionLog"] = relationship(back_populates="decisions")
