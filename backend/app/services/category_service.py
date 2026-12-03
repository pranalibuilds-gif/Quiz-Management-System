from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.category import Category
from app.models.quiz import Quiz
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate

CATEGORY_NAME_CONSTRAINTS = {"uq_categories_name", "uq_categories_name_lower"}
CATEGORY_REFERENCE_CONSTRAINTS = {
    "fk_quizzes_category_id_categories",
    "fk_quiz_versions_category_id_categories",
}


def _constraint_name(error: IntegrityError) -> str | None:
    return getattr(error.orig, "constraint_name", None) or getattr(
        getattr(error.orig, "__cause__", None),
        "constraint_name",
        None,
    )


async def list_categories(session: AsyncSession) -> list[CategoryOut]:
    rows = (
        await session.execute(
            select(Category, func.count(Quiz.id))
            .outerjoin(Quiz, Quiz.category_id == Category.id)
            .group_by(Category.id)
            .order_by(func.lower(Category.name), Category.id)
        )
    ).all()
    return [
        CategoryOut(
            id=category.id,
            name=category.name,
            description=category.description,
            created_at=category.created_at,
            quiz_count=quiz_count,
        )
        for category, quiz_count in rows
    ]


async def create_category(session: AsyncSession, payload: CategoryCreate) -> Category:
    category = Category(name=payload.name.strip(), description=payload.description)
    session.add(category)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if _constraint_name(exc) in CATEGORY_NAME_CONSTRAINTS:
            raise ConflictError("A category with this name already exists.") from exc
        raise
    await session.refresh(category)
    return category


async def update_category(
    session: AsyncSession,
    category_id: UUID,
    payload: CategoryUpdate,
) -> Category:
    category = await session.scalar(
        select(Category).where(Category.id == category_id).with_for_update()
    )
    if category is None:
        raise NotFoundError("Category not found.")
    category.name = payload.name.strip()
    category.description = payload.description
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if _constraint_name(exc) in CATEGORY_NAME_CONSTRAINTS:
            raise ConflictError("A category with this name already exists.") from exc
        raise
    return category


async def delete_category(session: AsyncSession, category_id: UUID) -> None:
    category = await session.scalar(
        select(Category).where(Category.id == category_id).with_for_update()
    )
    if category is None:
        raise NotFoundError("Category not found.")
    await session.delete(category)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if _constraint_name(exc) in CATEGORY_REFERENCE_CONSTRAINTS:
            raise ConflictError("Categories referenced by quizzes cannot be deleted.") from exc
        raise
