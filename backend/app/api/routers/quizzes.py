from typing import Annotated, Literal, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db_session, require_admin
from app.core.exceptions import ValidationError
from app.models.enums import Difficulty, UserRole
from app.models.user import User
from app.schemas.quiz import (
    QuizAdminOut,
    QuizCreate,
    QuizStatusUpdate,
    QuizStudentDetailOut,
    QuizStudentListOut,
    QuizUpdate,
)
from app.services.quiz_service import (
    create_quiz,
    delete_quiz,
    get_admin_quiz,
    get_student_quiz_detail,
    list_admin_quizzes,
    list_student_quizzes,
    update_quiz,
    update_quiz_status,
)

router = APIRouter(prefix="/quizzes", tags=["quizzes"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
ActiveUser: TypeAlias = Annotated[User, Depends(get_current_active_user)]  # noqa: UP040
AdminUser: TypeAlias = Annotated[User, Depends(require_admin)]  # noqa: UP040


@router.get("", response_model=list[QuizAdminOut | QuizStudentListOut])
async def get_quizzes(
    session: DbSession,
    user: ActiveUser,
    search: Annotated[str | None, Query(max_length=200)] = None,
    category_id: UUID | None = None,
    difficulty: Difficulty | None = None,
    min_duration: Annotated[int | None, Query(ge=1)] = None,
    max_duration: Annotated[int | None, Query(ge=1)] = None,
    sort: Literal["newest", "popularity"] = "newest",
) -> list[QuizAdminOut | QuizStudentListOut]:
    if search is not None and not search.strip():
        raise ValidationError("Search cannot contain only whitespace.")
    if user.role == UserRole.ADMIN:
        return await list_admin_quizzes(session)
    return await list_student_quizzes(
        session,
        search=search,
        category_id=category_id,
        difficulty=difficulty,
        min_duration=min_duration,
        max_duration=max_duration,
        sort=sort,
    )


@router.post("", response_model=QuizAdminOut, status_code=status.HTTP_201_CREATED)
async def post_quiz(
    payload: QuizCreate,
    session: DbSession,
    _: AdminUser,
) -> QuizAdminOut:
    return await create_quiz(session, payload)


@router.get("/{quiz_id}", response_model=QuizAdminOut | QuizStudentDetailOut)
async def get_quiz(
    quiz_id: UUID,
    session: DbSession,
    user: ActiveUser,
) -> QuizAdminOut | QuizStudentDetailOut:
    if user.role == UserRole.ADMIN:
        return await get_admin_quiz(session, quiz_id)
    return await get_student_quiz_detail(session, quiz_id, user.id)


@router.put("/{quiz_id}", response_model=QuizAdminOut)
async def put_quiz(
    quiz_id: UUID,
    payload: QuizUpdate,
    session: DbSession,
    _: AdminUser,
) -> QuizAdminOut:
    return await update_quiz(session, quiz_id, payload)


@router.patch("/{quiz_id}/status", response_model=QuizAdminOut)
async def patch_quiz_status(
    quiz_id: UUID,
    payload: QuizStatusUpdate,
    session: DbSession,
    _: AdminUser,
) -> QuizAdminOut:
    return await update_quiz_status(session, quiz_id, payload.status)


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_quiz(
    quiz_id: UUID,
    session: DbSession,
    _: AdminUser,
) -> Response:
    await delete_quiz(session, quiz_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
