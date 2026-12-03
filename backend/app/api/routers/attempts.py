from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_app_settings, get_current_active_user, get_db_session, require_student
from app.core.config import Settings
from app.models.user import User
from app.schemas.attempt import (
    ActiveAttemptOut,
    AttemptResultOut,
    AttemptSummaryOut,
    SaveAnswerRequest,
)
from app.services.attempt_service import (
    get_active_attempt,
    get_attempt_result,
    list_attempts,
    save_answer,
    start_or_resume_attempt,
    submit_attempt,
)

router = APIRouter(tags=["attempts"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
ActiveUser: TypeAlias = Annotated[User, Depends(get_current_active_user)]  # noqa: UP040
StudentUser: TypeAlias = Annotated[User, Depends(require_student)]  # noqa: UP040
AppSettings: TypeAlias = Annotated[Settings, Depends(get_app_settings)]  # noqa: UP040


@router.post(
    "/quizzes/{quiz_id}/start",
    response_model=ActiveAttemptOut,
)
async def start_quiz_attempt(
    quiz_id: UUID,
    session: DbSession,
    settings: AppSettings,
    student: StudentUser,
) -> ActiveAttemptOut:
    return await start_or_resume_attempt(session, settings, student, quiz_id)


@router.get(
    "/attempts/{attempt_id}/active",
    response_model=ActiveAttemptOut,
)
async def get_active_quiz_attempt(
    attempt_id: UUID,
    session: DbSession,
    settings: AppSettings,
    student: StudentUser,
) -> ActiveAttemptOut:
    return await get_active_attempt(session, settings, student, attempt_id)


@router.put(
    "/attempts/{attempt_id}/answers",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def put_attempt_answer(
    attempt_id: UUID,
    payload: SaveAnswerRequest,
    session: DbSession,
    settings: AppSettings,
    student: StudentUser,
) -> Response:
    await save_answer(session, settings, student, attempt_id, payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=AttemptResultOut,
)
async def post_attempt_submission(
    attempt_id: UUID,
    session: DbSession,
    settings: AppSettings,
    student: StudentUser,
) -> AttemptResultOut:
    return await submit_attempt(session, settings, student, attempt_id)


@router.get("/attempts", response_model=list[AttemptSummaryOut])
async def get_attempt_history(
    session: DbSession,
    student: StudentUser,
) -> list[AttemptSummaryOut]:
    return await list_attempts(session, student)


@router.get("/attempts/{attempt_id}", response_model=AttemptResultOut)
async def get_attempt_review(
    attempt_id: UUID,
    session: DbSession,
    user: ActiveUser,
) -> AttemptResultOut:
    return await get_attempt_result(session, user, attempt_id)
