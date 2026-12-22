from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import (
    Enum as SqlEnum,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import DateTime, Uuid

from app.db.base import Base
from app.models.enums import Difficulty, QuizStatus
from app.models.timestamps import CreatedAtMixin


class Quiz(CreatedAtMixin, Base):
    __tablename__ = "quizzes"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_quizzes_duration_positive"),
        CheckConstraint(
            "passing_percentage >= 0 AND passing_percentage <= 100",
            name="ck_quizzes_passing_percentage_range",
        ),
        CheckConstraint("max_attempts >= 1", name="ck_quizzes_max_attempts_positive"),
        CheckConstraint(
            "negative_mark_penalty >= 0",
            name="ck_quizzes_negative_mark_penalty_nonnegative",
        ),
        CheckConstraint(
            "starts_at IS NULL OR ends_at IS NULL OR ends_at > starts_at",
            name="ck_quizzes_schedule_order",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["quiz_versions.quiz_id", "quiz_versions.id"],
            name="fk_quizzes_current_version_quiz_version",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        Index("ix_quizzes_category_id", "category_id"),
        Index("ix_quizzes_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    difficulty: Mapped[Difficulty] = mapped_column(
        SqlEnum(
            Difficulty,
            name="difficulty",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    passing_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    negative_mark_penalty: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default="0.00",
    )
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(2048))
    status: Mapped[QuizStatus] = mapped_column(
        SqlEnum(
            QuizStatus,
            name="quiz_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        server_default=QuizStatus.DRAFT.value,
    )
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_version_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class QuizVersion(CreatedAtMixin, Base):
    __tablename__ = "quiz_versions"
    __table_args__ = (
        CheckConstraint("duration_minutes > 0", name="ck_quiz_versions_duration_positive"),
        CheckConstraint(
            "passing_percentage >= 0 AND passing_percentage <= 100",
            name="ck_quiz_versions_passing_percentage_range",
        ),
        CheckConstraint("max_attempts >= 1", name="ck_quiz_versions_max_attempts_positive"),
        CheckConstraint(
            "negative_mark_penalty >= 0",
            name="ck_quiz_versions_negative_mark_penalty_nonnegative",
        ),
        ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_quiz_versions_category_id_categories",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("quiz_id", "version_number", name="uq_quiz_versions_quiz_version"),
        UniqueConstraint("quiz_id", "id", name="uq_quiz_versions_quiz_id_id"),
        Index("ix_quiz_versions_category_id", "category_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    quiz_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("quizzes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    category_name: Mapped[str] = mapped_column(String(120), nullable=False)
    difficulty: Mapped[Difficulty] = mapped_column(
        SqlEnum(
            Difficulty,
            name="difficulty",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    passing_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    negative_mark_penalty: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default="0.00",
    )
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    questions_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class Question(CreatedAtMixin, Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint("marks >= 1", name="ck_questions_marks_positive"),
        UniqueConstraint("quiz_id", "order_index", name="uq_questions_quiz_order"),
        Index("ix_questions_quiz_id", "quiz_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    quiz_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("quizzes.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    marks: Mapped[int] = mapped_column(Integer, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[Difficulty] = mapped_column(
        SqlEnum(
            Difficulty,
            name="difficulty",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)


class Option(CreatedAtMixin, Base):
    __tablename__ = "options"
    __table_args__ = (
        UniqueConstraint("question_id", "order_index", name="uq_options_question_order"),
        Index("ix_options_question_id", "question_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    question_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
    )
    option_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(nullable=False, server_default="false")
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
