import secrets
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.attempt import Attempt
from app.models.certificate import Certificate
from app.models.enums import AttemptStatus, UserRole
from app.models.quiz import QuizVersion
from app.models.user import User
from app.schemas.certificate import CertificateAdminOut, CertificatePublicVerifyOut
from app.services.pdf_service import render_certificate_pdf


async def issue_certificate_if_passed(
    session: AsyncSession,
    attempt: Attempt,
    user: User,
    quiz_version: QuizVersion,
    db_now: datetime,
) -> Certificate | None:
    if (
        attempt.status not in {AttemptStatus.COMPLETED, AttemptStatus.EXPIRED}
        or attempt.percentage is None
        or attempt.percentage < quiz_version.passing_percentage
    ):
        return None

    existing = await session.scalar(
        select(Certificate).where(Certificate.attempt_id == attempt.id)
    )
    if existing is not None:
        return existing

    certificate = Certificate(
        attempt_id=attempt.id,
        verification_code=secrets.token_urlsafe(16),
        recipient_name=user.name,
        quiz_title=quiz_version.title,
        percentage_snapshot=attempt.percentage,
        issued_at=db_now,
    )
    session.add(certificate)
    await session.flush()
    return certificate


async def get_attempt_certificate(
    session: AsyncSession,
    attempt_id: UUID,
    user: User,
) -> tuple[Certificate, bytes]:
    attempt = await session.scalar(select(Attempt).where(Attempt.id == attempt_id))
    if attempt is None:
        raise NotFoundError("Certificate not found.")
    if user.role != UserRole.ADMIN and attempt.user_id != user.id:
        raise NotFoundError("Certificate not found.")

    certificate = await session.scalar(
        select(Certificate).where(Certificate.attempt_id == attempt.id)
    )
    if certificate is None:
        raise NotFoundError("A passing certificate was not found.")
    if certificate.revoked_at is not None:
        raise ConflictError("This certificate has been revoked.")
    return certificate, render_certificate_pdf(certificate)


async def verify_certificate_public(
    session: AsyncSession,
    verification_code: str,
) -> CertificatePublicVerifyOut:
    certificate = await session.scalar(
        select(Certificate).where(Certificate.verification_code == verification_code)
    )
    if certificate is None:
        raise NotFoundError("Certificate not found.")
    return CertificatePublicVerifyOut(
        verification_code=certificate.verification_code,
        status="REVOKED" if certificate.revoked_at is not None else "VALID",
        recipient_name=certificate.recipient_name,
        quiz_title=certificate.quiz_title,
        percentage=certificate.percentage_snapshot,
        issued_at=certificate.issued_at,
        revoked_at=certificate.revoked_at,
    )


async def revoke_certificate(
    session: AsyncSession,
    certificate_id: UUID,
    reason: str | None,
    db_now: datetime,
) -> CertificateAdminOut:
    certificate = await session.scalar(
        select(Certificate).where(Certificate.id == certificate_id).with_for_update()
    )
    if certificate is None:
        raise NotFoundError("Certificate not found.")
    if certificate.revoked_at is None:
        certificate.revoked_at = db_now
        certificate.revocation_reason = reason
        await session.commit()
        await session.refresh(certificate)
    return CertificateAdminOut(
        id=certificate.id,
        attempt_id=certificate.attempt_id,
        verification_code=certificate.verification_code,
        status="REVOKED",
        recipient_name=certificate.recipient_name,
        quiz_title=certificate.quiz_title,
        percentage=certificate.percentage_snapshot,
        issued_at=certificate.issued_at,
        revoked_at=certificate.revoked_at,
        revocation_reason=certificate.revocation_reason,
    )
