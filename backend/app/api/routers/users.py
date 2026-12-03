from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_admin
from app.core.exceptions import ValidationError
from app.models.enums import UserStatus
from app.models.user import User
from app.schemas.user import (
    AdminUserDetailOut,
    AdminUserListOut,
    UpdateUserStatusRequest,
)
from app.services.user_service import (
    delete_student,
    get_student_detail,
    list_students,
    update_student_status,
)

router = APIRouter(prefix="/users", tags=["user management"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
AdminUser: TypeAlias = Annotated[User, Depends(require_admin)]  # noqa: UP040


@router.get("", response_model=AdminUserListOut)
async def get_students(
    session: DbSession,
    _: AdminUser,
    search: Annotated[str | None, Query(max_length=200)] = None,
    student_status: Annotated[UserStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminUserListOut:
    if search is not None and not search.strip():
        raise ValidationError("Search cannot contain only whitespace.")
    return await list_students(
        session,
        search=search,
        status=student_status,
        limit=limit,
        offset=offset,
    )


@router.get("/{user_id}", response_model=AdminUserDetailOut)
async def get_student(
    user_id: UUID,
    session: DbSession,
    _: AdminUser,
) -> AdminUserDetailOut:
    return await get_student_detail(session, user_id)


@router.patch("/{user_id}/status", status_code=status.HTTP_204_NO_CONTENT)
async def set_student_status(
    user_id: UUID,
    payload: UpdateUserStatusRequest,
    session: DbSession,
    admin: AdminUser,
) -> Response:
    await update_student_status(
        session,
        user_id,
        payload.status,
        current_user_id=admin.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_student(
    user_id: UUID,
    session: DbSession,
    admin: AdminUser,
) -> Response:
    await delete_student(session, user_id, current_user_id=admin.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
