from sqlalchemy import CheckConstraint, DateTime
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base
from app.models import (
    Attempt,
    AttemptAnswer,
    Certificate,
    NotificationLog,
    Question,
    Quiz,
    QuizVersion,
)


def test_model_registry_includes_all_tables() -> None:
    assert set(Base.metadata.tables) == {
        "users",
        "password_reset_tokens",
        "categories",
        "quizzes",
        "quiz_versions",
        "questions",
        "options",
        "attempts",
        "attempt_answers",
        "certificates",
        "notification_logs",
    }
    assert any(
        constraint.name == "uq_certificates_attempt_id"
        for constraint in Certificate.__table__.constraints
    )
    assert any(
        constraint.name == "uq_certificates_verification_code"
        for constraint in Certificate.__table__.constraints
    )
    notification_index = next(
        index
        for index in NotificationLog.__table__.indexes
        if index.name == "uq_notification_attempt_event"
    )
    assert notification_index.unique
    assert str(notification_index.dialect_options["postgresql"]["where"]) == (
        "attempt_id IS NOT NULL"
    )


def test_timestamp_columns_are_timezone_aware() -> None:
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, DateTime):
                assert column.type.timezone, f"{table.name}.{column.name} must be TIMESTAMPTZ"


def test_database_schema_encodes_attempt_and_snapshot_invariants() -> None:
    active_attempt_index = next(
        index
        for index in Attempt.__table__.indexes
        if index.name == "uq_one_active_attempt_per_user_quiz"
    )
    assert active_attempt_index.unique
    assert str(active_attempt_index.dialect_options["postgresql"]["where"]) == (
        "status = 'IN_PROGRESS'"
    )
    assert isinstance(QuizVersion.__table__.c.questions_snapshot.type, JSONB)
    assert isinstance(Attempt.__table__.c.question_order.type, JSONB)
    assert isinstance(Attempt.__table__.c.option_orders.type, JSONB)
    assert any(
        isinstance(constraint, CheckConstraint) and constraint.name == "ck_questions_marks_positive"
        for constraint in Question.__table__.constraints
    )
    assert any(
        constraint.name == "fk_attempts_quiz_version_matches_quiz"
        for constraint in Attempt.__table__.constraints
    )
    assert any(
        constraint.name == "fk_quizzes_current_version_quiz_version"
        for constraint in Quiz.__table__.constraints
    )
    assert AttemptAnswer.__table__.c.answered_at.type.timezone
    assert Quiz.__table__.c.starts_at.type.timezone
