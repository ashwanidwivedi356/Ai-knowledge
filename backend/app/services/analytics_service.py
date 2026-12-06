from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.logs import DecisionExecutionLog, QuestionLog, QuestionStatus
from app.schemas.common import AnalyticsOverview, RecentQuestion


def overview(db: Session, organization_id: str) -> AnalyticsOverview:
    by_status = dict(db.execute(
        select(QuestionLog.status, func.count()).where(QuestionLog.organization_id == organization_id)
        .group_by(QuestionLog.status)).all())
    by_type = dict(db.execute(
        select(QuestionLog.question_type, func.count())
        .where(QuestionLog.organization_id == organization_id, QuestionLog.question_type.is_not(None))
        .group_by(QuestionLog.question_type)).all())
    decisions = db.scalar(select(func.count(DecisionExecutionLog.id))
                          .where(DecisionExecutionLog.organization_id == organization_id)) or 0
    documents = db.scalar(select(func.count(Document.id)).where(Document.organization_id == organization_id)) or 0
    recent = db.scalars(select(QuestionLog).where(QuestionLog.organization_id == organization_id)
                        .order_by(QuestionLog.created_at.desc()).limit(10))
    return AnalyticsOverview(
        total_questions=sum(by_status.values()),
        answered=by_status.get(QuestionStatus.ANSWERED, 0),
        no_answer=by_status.get(QuestionStatus.NO_ANSWER, 0),
        needs_review=by_status.get(QuestionStatus.NEEDS_REVIEW, 0),
        errors=by_status.get(QuestionStatus.ERROR, 0),
        decisions_executed=decisions,
        by_question_type=by_type,
        document_count=documents,
        recent_questions=[RecentQuestion(id=q.id, question=q.question, status=q.status,
                                         question_type=q.question_type, verdict=q.verdict,
                                         latency_ms=q.latency_ms, created_at=q.created_at) for q in recent],
    )
