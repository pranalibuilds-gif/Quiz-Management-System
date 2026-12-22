"""Add verifiable PDF certificates.

Revision ID: 0004_v2_certificates
Revises: 0003_v2_negative_marking
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_v2_certificates"
down_revision: str | None = "0003_v2_negative_marking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "certificates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("verification_code", sa.String(length=64), nullable=False),
        sa.Column("recipient_name", sa.String(length=150), nullable=False),
        sa.Column("quiz_title", sa.String(length=200), nullable=False),
        sa.Column("percentage_snapshot", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["attempts.id"],
            name="fk_certificates_attempt_id_attempts",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_certificates"),
        sa.UniqueConstraint("attempt_id", name="uq_certificates_attempt_id"),
        sa.UniqueConstraint("verification_code", name="uq_certificates_verification_code"),
    )

def downgrade() -> None:
    op.drop_table("certificates")
