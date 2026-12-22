"""Add quiz-level negative marking and fractional attempt scores.

Revision ID: 0003_v2_negative_marking
Revises: 0002_category_name_lower
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_v2_negative_marking"
down_revision: str | None = "0002_category_name_lower"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "quizzes",
        sa.Column(
            "negative_mark_penalty",
            sa.Numeric(precision=5, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_quizzes_negative_mark_penalty_nonnegative",
        "quizzes",
        "negative_mark_penalty >= 0",
    )

    op.add_column(
        "quiz_versions",
        sa.Column(
            "negative_mark_penalty",
            sa.Numeric(precision=5, scale=2),
            server_default=sa.text("0.00"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_quiz_versions_negative_mark_penalty_nonnegative",
        "quiz_versions",
        "negative_mark_penalty >= 0",
    )

    op.alter_column(
        "attempts",
        "score",
        existing_type=sa.Integer(),
        type_=sa.Numeric(precision=7, scale=2),
        postgresql_using="score::numeric",
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "attempts",
        "score",
        existing_type=sa.Numeric(precision=7, scale=2),
        type_=sa.Integer(),
        postgresql_using="ROUND(score)::integer",
        existing_nullable=True,
    )
    op.drop_constraint(
        "ck_quiz_versions_negative_mark_penalty_nonnegative",
        "quiz_versions",
        type_="check",
    )
    op.drop_column("quiz_versions", "negative_mark_penalty")
    op.drop_constraint(
        "ck_quizzes_negative_mark_penalty_nonnegative",
        "quizzes",
        type_="check",
    )
    op.drop_column("quizzes", "negative_mark_penalty")
