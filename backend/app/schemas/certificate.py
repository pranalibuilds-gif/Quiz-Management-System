from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class CertificatePublicVerifyOut(BaseModel):
    verification_code: str
    status: Literal["VALID", "REVOKED"]
    recipient_name: str
    quiz_title: str
    percentage: Decimal
    passed: Literal[True] = True
    issued_at: datetime
    revoked_at: datetime | None


class CertificateRevokeRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class CertificateAdminOut(BaseModel):
    id: UUID
    attempt_id: UUID
    verification_code: str
    status: Literal["VALID", "REVOKED"]
    recipient_name: str
    quiz_title: str
    percentage: Decimal
    issued_at: datetime
    revoked_at: datetime | None
    revocation_reason: str | None
