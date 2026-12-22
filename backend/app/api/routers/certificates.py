from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db_session, require_admin
from app.core.rate_limit import enforce_certificate_verification_rate_limit
from app.models.user import User
from app.schemas.certificate import (
    CertificateAdminOut,
    CertificatePublicVerifyOut,
    CertificateRevokeRequest,
)
from app.services.certificate_service import (
    get_attempt_certificate,
    revoke_certificate,
    verify_certificate_public,
)

router = APIRouter(tags=["certificates"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
ActiveUser: TypeAlias = Annotated[User, Depends(get_current_active_user)]  # noqa: UP040
AdminUser: TypeAlias = Annotated[User, Depends(require_admin)]  # noqa: UP040


@router.get("/attempts/{attempt_id}/certificate")
async def download_attempt_certificate(
    attempt_id: UUID,
    session: DbSession,
    user: ActiveUser,
) -> Response:
    certificate, pdf_bytes = await get_attempt_certificate(session, attempt_id, user)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="certificate-{certificate.id}.pdf"'
        },
    )


@router.get(
    "/certificates/verify/{verification_code}",
    response_model=CertificatePublicVerifyOut,
    dependencies=[Depends(enforce_certificate_verification_rate_limit)],
)
async def verify_certificate(
    verification_code: Annotated[str, Path(min_length=1, max_length=64)],
    session: DbSession,
) -> CertificatePublicVerifyOut:
    return await verify_certificate_public(session, verification_code)


@router.patch(
    "/admin/certificates/{certificate_id}/revoke",
    response_model=CertificateAdminOut,
)
async def admin_revoke_certificate(
    certificate_id: UUID,
    session: DbSession,
    _: AdminUser,
    payload: CertificateRevokeRequest | None = None,
) -> CertificateAdminOut:
    db_now = await session.scalar(select(func.clock_timestamp()))
    if db_now is None:
        raise RuntimeError("PostgreSQL did not return the database clock timestamp.")
    return await revoke_certificate(
        session,
        certificate_id,
        payload.reason if payload is not None else None,
        db_now,
    )
