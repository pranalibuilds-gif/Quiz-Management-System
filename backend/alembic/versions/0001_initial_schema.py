"""Create the initial quiz management schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

user_role = postgresql.ENUM("ADMIN", "STUDENT", name="user_role", create_type=False)
user_status = postgresql.ENUM("ACTIVE", "INACTIVE", name="user_status", create_type=False)
difficulty = postgresql.ENUM("EASY", "MEDIUM", "HARD", name="difficulty", create_type=False)
quiz_status = postgresql.ENUM(
    "DRAFT",
    "PUBLISHED",
    "UNPUBLISHED",
    name="quiz_status",
    create_type=False,
)
attempt_status = postgresql.ENUM(
    "IN_PROGRESS",
    "COMPLETED",
    "EXPIRED",
    name="attempt_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    for enum_type in (user_role, user_status, difficulty, quiz_status, attempt_status):
        enum_type.create(bind, checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", user_role, nullable=False),
        sa.Column(
            "status",
            user_status,
            server_default=sa.text("'ACTIVE'"),
            nullable=False,
        ),
        sa.Column("token_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)

    op.create_table(
        "categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
        sa.UniqueConstraint("name", name="uq_categories_name"),
    )

    op.create_table(
        "quizzes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("difficulty", difficulty, nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("passing_percentage", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("thumbnail_url", sa.String(length=2048), nullable=True),
        sa.Column(
            "status",
            quiz_status,
            server_default=sa.text("'DRAFT'"),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("duration_minutes > 0", name="ck_quizzes_duration_positive"),
        sa.CheckConstraint(
            "passing_percentage >= 0 AND passing_percentage <= 100",
            name="ck_quizzes_passing_percentage_range",
        ),
        sa.CheckConstraint("max_attempts >= 1", name="ck_quizzes_max_attempts_positive"),
        sa.CheckConstraint(
            "starts_at IS NULL OR ends_at IS NULL OR ends_at > starts_at",
            name="ck_quizzes_schedule_order",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_quizzes_category_id_categories",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_quizzes"),
    )
    op.create_index("ix_quizzes_category_id", "quizzes", ["category_id"])
    op.create_index("ix_quizzes_status", "quizzes", ["status"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_password_reset_tokens_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_password_reset_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
    )
    op.create_index(
        "ix_password_reset_tokens_user_expires",
        "password_reset_tokens",
        ["user_id", "expires_at"],
    )

    op.create_table(
        "quiz_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quiz_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_name", sa.String(length=120), nullable=False),
        sa.Column("difficulty", difficulty, nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("passing_percentage", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("questions_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("duration_minutes > 0", name="ck_quiz_versions_duration_positive"),
        sa.CheckConstraint(
            "passing_percentage >= 0 AND passing_percentage <= 100",
            name="ck_quiz_versions_passing_percentage_range",
        ),
        sa.CheckConstraint("max_attempts >= 1", name="ck_quiz_versions_max_attempts_positive"),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_quiz_versions_category_id_categories",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quiz_id"],
            ["quizzes.id"],
            name="fk_quiz_versions_quiz_id_quizzes",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_quiz_versions"),
        sa.UniqueConstraint("quiz_id", "version_number", name="uq_quiz_versions_quiz_version"),
        sa.UniqueConstraint("quiz_id", "id", name="uq_quiz_versions_quiz_id_id"),
    )
    op.create_index("ix_quiz_versions_category_id", "quiz_versions", ["category_id"])
    op.create_foreign_key(
        "fk_quizzes_current_version_quiz_version",
        "quizzes",
        "quiz_versions",
        ["id", "current_version_id"],
        ["quiz_id", "id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "questions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quiz_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("marks", sa.Integer(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("difficulty", difficulty, nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("marks >= 1", name="ck_questions_marks_positive"),
        sa.ForeignKeyConstraint(
            ["quiz_id"],
            ["quizzes.id"],
            name="fk_questions_quiz_id_quizzes",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_questions"),
        sa.UniqueConstraint("quiz_id", "order_index", name="uq_questions_quiz_order"),
    )
    op.create_index("ix_questions_quiz_id", "questions", ["quiz_id"])

    op.create_table(
        "options",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("option_text", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name="fk_options_question_id_questions",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_options"),
        sa.UniqueConstraint("question_id", "order_index", name="uq_options_question_order"),
    )
    op.create_index("ix_options_question_id", "options", ["question_id"])

    op.create_table(
        "attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quiz_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quiz_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            attempt_status,
            server_default=sa.text("'IN_PROGRESS'"),
            nullable=False,
        ),
        sa.Column("question_order", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("option_orders", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("total_marks", sa.Integer(), nullable=False),
        sa.Column("percentage", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("correct_count", sa.Integer(), nullable=True),
        sa.Column("incorrect_count", sa.Integer(), nullable=True),
        sa.Column("unanswered_count", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("total_marks >= 1", name="ck_attempts_total_marks_positive"),
        sa.CheckConstraint("score IS NULL OR score >= 0", name="ck_attempts_score_nonnegative"),
        sa.CheckConstraint(
            "percentage IS NULL OR (percentage >= 0 AND percentage <= 100)",
            name="ck_attempts_percentage_range",
        ),
        sa.CheckConstraint(
            "correct_count IS NULL OR correct_count >= 0",
            name="ck_attempts_correct_count_nonnegative",
        ),
        sa.CheckConstraint(
            "incorrect_count IS NULL OR incorrect_count >= 0",
            name="ck_attempts_incorrect_count_nonnegative",
        ),
        sa.CheckConstraint(
            "unanswered_count IS NULL OR unanswered_count >= 0",
            name="ck_attempts_unanswered_count_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["quiz_id"],
            ["quizzes.id"],
            name="fk_attempts_quiz_id_quizzes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quiz_id", "quiz_version_id"],
            ["quiz_versions.quiz_id", "quiz_versions.id"],
            name="fk_attempts_quiz_version_matches_quiz",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_attempts_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_attempts"),
    )
    op.create_index(
        "uq_one_active_attempt_per_user_quiz",
        "attempts",
        ["user_id", "quiz_id"],
        unique=True,
        postgresql_where=sa.text("status = 'IN_PROGRESS'"),
    )
    op.create_index(
        "ix_attempts_user_quiz_status",
        "attempts",
        ["user_id", "quiz_id", "status"],
    )
    op.create_index("ix_attempts_quiz_status", "attempts", ["quiz_id", "status"])
    op.create_index("ix_attempts_status_expires_at", "attempts", ["status", "expires_at"])
    op.create_index("ix_attempts_finalized_at", "attempts", ["finalized_at"])

    op.create_table(
        "attempt_answers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("selected_option_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["attempts.id"],
            name="fk_attempt_answers_attempt_id_attempts",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_attempt_answers"),
        sa.UniqueConstraint(
            "attempt_id",
            "question_id",
            name="uq_attempt_answers_attempt_question",
        ),
    )
    op.create_index("ix_attempt_answers_attempt_id", "attempt_answers", ["attempt_id"])


def downgrade() -> None:
    op.drop_index("ix_attempt_answers_attempt_id", table_name="attempt_answers")
    op.drop_table("attempt_answers")
    op.drop_index("ix_attempts_finalized_at", table_name="attempts")
    op.drop_index("ix_attempts_status_expires_at", table_name="attempts")
    op.drop_index("ix_attempts_quiz_status", table_name="attempts")
    op.drop_index("ix_attempts_user_quiz_status", table_name="attempts")
    op.drop_index("uq_one_active_attempt_per_user_quiz", table_name="attempts")
    op.drop_table("attempts")
    op.drop_index("ix_options_question_id", table_name="options")
    op.drop_table("options")
    op.drop_index("ix_questions_quiz_id", table_name="questions")
    op.drop_table("questions")
    op.drop_constraint(
        "fk_quizzes_current_version_quiz_version",
        "quizzes",
        type_="foreignkey",
    )
    op.drop_index("ix_quiz_versions_category_id", table_name="quiz_versions")
    op.drop_table("quiz_versions")
    op.drop_index("ix_password_reset_tokens_user_expires", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
    op.drop_index("ix_quizzes_status", table_name="quizzes")
    op.drop_index("ix_quizzes_category_id", table_name="quizzes")
    op.drop_table("quizzes")
    op.drop_table("categories")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_table("users")

    bind = op.get_bind()
    for enum_type in (attempt_status, quiz_status, difficulty, user_status, user_role):
        enum_type.drop(bind, checkfirst=True)
