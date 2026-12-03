from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_admin
from app.models.quiz import Quiz
from app.models.user import User
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate
from app.services.category_service import (
    create_category,
    delete_category,
    list_categories,
    update_category,
)

router = APIRouter(prefix="/categories", tags=["categories"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
AdminUser: TypeAlias = Annotated[User, Depends(require_admin)]  # noqa: UP040


@router.get("", response_model=list[CategoryOut])
async def get_categories(session: DbSession) -> list[CategoryOut]:
    return await list_categories(session)


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def post_category(
    payload: CategoryCreate,
    session: DbSession,
    _: AdminUser,
) -> CategoryOut:
    category = await create_category(session, payload)
    return CategoryOut(
        id=category.id,
        name=category.name,
        description=category.description,
        created_at=category.created_at,
        quiz_count=0,
    )


@router.put("/{category_id}", response_model=CategoryOut)
async def put_category(
    category_id: UUID,
    payload: CategoryUpdate,
    session: DbSession,
    _: AdminUser,
) -> CategoryOut:
    category = await update_category(session, category_id, payload)
    category_count = await session.scalar(
        select(func.count(Quiz.id)).where(Quiz.category_id == category.id)
    )
    return CategoryOut(
        id=category.id,
        name=category.name,
        description=category.description,
        created_at=category.created_at,
        quiz_count=category_count or 0,
    )


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_category(
    category_id: UUID,
    session: DbSession,
    _: AdminUser,
) -> Response:
    await delete_category(session, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
