from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_admin
from app.core.config import get_settings
from app.models.user import User
from app.schemas.question import QuestionAdminOut, QuestionCreate, QuestionUpdate
from app.schemas.question_import import QuestionImportReportOut
from app.services.question_import_service import import_questions
from app.services.question_service import (
    create_question,
    delete_question,
    list_quiz_questions,
    update_question,
)

router = APIRouter(tags=["questions"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
AdminUser: TypeAlias = Annotated[User, Depends(require_admin)]  # noqa: UP040


@router.get(
    "/quizzes/{quiz_id}/questions",
    response_model=list[QuestionAdminOut],
)
async def get_questions(
    quiz_id: UUID,
    session: DbSession,
    _: AdminUser,
) -> list[QuestionAdminOut]:
    return await list_quiz_questions(session, quiz_id)


@router.post(
    "/quizzes/{quiz_id}/questions",
    response_model=QuestionAdminOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_question(
    quiz_id: UUID,
    payload: QuestionCreate,
    session: DbSession,
    _: AdminUser,
) -> QuestionAdminOut:
    return await create_question(session, quiz_id, payload)


@router.post("/quizzes/{quiz_id}/questions/import", response_model=QuestionImportReportOut)
async def import_quiz_questions(
    quiz_id: UUID,
    file: UploadFile,
    session: DbSession,
    _: AdminUser,
) -> QuestionImportReportOut:
    settings = get_settings()
    data = await file.read(settings.import_max_file_bytes + 1)
    return await import_questions(
        session,
        quiz_id,
        file.filename or "",
        data,
        settings.import_max_file_bytes,
        settings.import_max_rows,
    )


@router.put("/questions/{question_id}", response_model=QuestionAdminOut)
async def put_question(
    question_id: UUID,
    payload: QuestionUpdate,
    session: DbSession,
    _: AdminUser,
) -> QuestionAdminOut:
    return await update_question(session, question_id, payload)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_question(
    question_id: UUID,
    session: DbSession,
    _: AdminUser,
) -> Response:
    await delete_question(session, question_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
