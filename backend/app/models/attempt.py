from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    text,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import DateTime, Uuid

from app.db.base import Base
from app.models.enums import AttemptStatus
from app.models.timestamps import CreatedAtMixin


class Attempt(CreatedAtMixin, Base):
    __tablename__ = "attempts"
    __table_args__ = (
        CheckConstraint("total_marks >= 1", name="ck_attempts_total_marks_positive"),
        CheckConstraint("score IS NULL OR score >= 0", name="ck_attempts_score_nonnegative"),
        CheckConstraint(
            "percentage IS NULL OR (percentage >= 0 AND percentage <= 100)",
            name="ck_attempts_percentage_range",
        ),
        CheckConstraint(
            "correct_count IS NULL OR correct_count >= 0",
            name="ck_attempts_correct_count_nonnegative",
        ),
        CheckConstraint(
            "incorrect_count IS NULL OR incorrect_count >= 0",
            name="ck_attempts_incorrect_count_nonnegative",
        ),
        CheckConstraint(
            "unanswered_count IS NULL OR unanswered_count >= 0",
            name="ck_attempts_unanswered_count_nonnegative",
        ),
        ForeignKeyConstraint(
            ["quiz_id", "quiz_version_id"],
            ["quiz_versions.quiz_id", "quiz_versions.id"],
            name="fk_attempts_quiz_version_matches_quiz",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_one_active_attempt_per_user_quiz",
            "user_id",
            "quiz_id",
            unique=True,
            postgresql_where=text("status = 'IN_PROGRESS'"),
        ),
        Index("ix_attempts_user_quiz_status", "user_id", "quiz_id", "status"),
        Index("ix_attempts_quiz_status", "quiz_id", "status"),
        Index("ix_attempts_status_expires_at", "status", "expires_at"),
        Index("ix_attempts_finalized_at", "finalized_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    quiz_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("quizzes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quiz_version_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[AttemptStatus] = mapped_column(
        SqlEnum(
            AttemptStatus,
            name="attempt_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        server_default=AttemptStatus.IN_PROGRESS.value,
    )
    question_order: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    option_orders: Mapped[dict[str, list[str]]] = mapped_column(JSONB, nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    total_marks: Mapped[int] = mapped_column(Integer, nullable=False)
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    correct_count: Mapped[int | None] = mapped_column(Integer)
    incorrect_count: Mapped[int | None] = mapped_column(Integer)
    unanswered_count: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AttemptAnswer(CreatedAtMixin, Base):
    __tablename__ = "attempt_answers"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_attempt_answers_attempt_question"),
        Index("ix_attempt_answers_attempt_id", "attempt_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("attempts.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    selected_option_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
