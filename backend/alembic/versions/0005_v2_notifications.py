"""Add notification audit and idempotency records.

Revision ID: 0005_v2_notifications
Revises: 0004_v2_certificates
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_v2_notifications"
down_revision: str | None = "0004_v2_certificates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

notification_event_type = postgresql.ENUM(
    "PASSWORD_RESET",
    "QUIZ_COMPLETED",
    "CERTIFICATE_EARNED",
    name="notification_event_type",
    create_type=False,
)
notification_status = postgresql.ENUM(
    "SENT",
    "FAILED",
    "SKIPPED",
    name="notification_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    notification_event_type.create(bind, checkfirst=True)
    notification_status.create(bind, checkfirst=True)

    op.create_table(
        "notification_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", notification_event_type, nullable=False),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("status", notification_status, nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_notification_logs_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["attempts.id"],
            name="fk_notification_logs_attempt_id_attempts",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notification_logs"),
    )
    op.create_index(
        "uq_notification_attempt_event",
        "notification_logs",
        ["attempt_id", "event_type"],
        unique=True,
        postgresql_where=sa.text("attempt_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_notification_attempt_event", table_name="notification_logs")
    op.drop_table("notification_logs")
    notification_status.drop(op.get_bind(), checkfirst=True)
    notification_event_type.drop(op.get_bind(), checkfirst=True)
