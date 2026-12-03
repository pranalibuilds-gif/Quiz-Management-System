from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_admin, require_student
from app.models.enums import AttemptStatus
from app.models.user import User
from app.schemas.analytics import (
    AdminAttemptListOut,
    AdminDashboardOut,
    StudentDashboardOut,
)
from app.schemas.attempt import AttemptResultOut
from app.services.analytics_service import (
    get_admin_attempt_detail,
    get_admin_dashboard,
    get_student_dashboard,
    list_admin_attempts,
)

router = APIRouter(tags=["analytics"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
AdminUser: TypeAlias = Annotated[User, Depends(require_admin)]  # noqa: UP040
StudentUser: TypeAlias = Annotated[User, Depends(require_student)]  # noqa: UP040


@router.get("/student/dashboard", response_model=StudentDashboardOut)
async def student_dashboard(
    session: DbSession,
    student: StudentUser,
) -> StudentDashboardOut:
    return await get_student_dashboard(session, student.id)


@router.get("/admin/dashboard", response_model=AdminDashboardOut)
async def admin_dashboard(
    session: DbSession,
    _: AdminUser,
) -> AdminDashboardOut:
    return await get_admin_dashboard(session)


@router.get("/admin/attempts", response_model=AdminAttemptListOut)
async def admin_attempts(
    session: DbSession,
    _: AdminUser,
    quiz_id: UUID | None = None,
    user_id: UUID | None = None,
    status: AttemptStatus | None = None,
    passed: bool | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AdminAttemptListOut:
    return await list_admin_attempts(
        session,
        quiz_id=quiz_id,
        user_id=user_id,
        status=status,
        passed_filter=passed,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/attempts/{attempt_id}", response_model=AttemptResultOut)
async def admin_attempt_detail(
    attempt_id: UUID,
    session: DbSession,
    admin: AdminUser,
) -> AttemptResultOut:
    return await get_admin_attempt_detail(session, admin, attempt_id)
