from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.attempt import Attempt
from app.models.enums import AttemptStatus, UserRole, UserStatus
from app.models.quiz import QuizVersion
from app.models.user import User
from app.schemas.user import (
    AdminAttemptHistoryItemOut,
    AdminUserDetailOut,
    AdminUserListItemOut,
    AdminUserListOut,
)


def _student_stats_subquery():
    return (
        select(
            Attempt.user_id.label("user_id"),
            func.count(func.distinct(Attempt.quiz_id)).label("quizzes_attempted"),
            func.round(func.avg(Attempt.percentage), 2).label("average_score"),
            func.max(Attempt.percentage).label("highest_score"),
        )
        .where(
            Attempt.status.in_([AttemptStatus.COMPLETED, AttemptStatus.EXPIRED]),
            Attempt.percentage.is_not(None),
        )
        .group_by(Attempt.user_id)
        .subquery()
    )


def _item_from_row(row) -> AdminUserListItemOut:
    return AdminUserListItemOut(
        id=row.id,
        name=row.name,
        email=row.email,
        status=row.status,
        created_at=row.created_at,
        quizzes_attempted=row.quizzes_attempted or 0,
        average_score=row.average_score,
        highest_score=row.highest_score,
    )


async def list_students(
    session: AsyncSession,
    *,
    search: str | None,
    status: UserStatus | None,
    limit: int,
    offset: int,
) -> AdminUserListOut:
    conditions = [User.role == UserRole.STUDENT]
    if status is not None:
        conditions.append(User.status == status)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(or_(User.name.ilike(pattern), User.email.ilike(pattern)))

    total = await session.scalar(select(func.count(User.id)).where(*conditions)) or 0
    stats = _student_stats_subquery()
    rows = (
        await session.execute(
            select(
                User.id,
                User.name,
                User.email,
                User.status,
                User.created_at,
                stats.c.quizzes_attempted,
                stats.c.average_score,
                stats.c.highest_score,
            )
            .outerjoin(stats, stats.c.user_id == User.id)
            .where(*conditions)
            .order_by(User.created_at.desc(), User.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return AdminUserListOut(
        items=[_item_from_row(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


async def get_student_detail(session: AsyncSession, user_id: UUID) -> AdminUserDetailOut:
    stats = _student_stats_subquery()
    row = (
        await session.execute(
            select(
                User.id,
                User.name,
                User.email,
                User.status,
                User.created_at,
                stats.c.quizzes_attempted,
                stats.c.average_score,
                stats.c.highest_score,
            )
            .outerjoin(stats, stats.c.user_id == User.id)
            .where(User.id == user_id, User.role == UserRole.STUDENT)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Student not found.")

    attempts = (
        await session.execute(
            select(
                Attempt.id,
                Attempt.quiz_id,
                QuizVersion.title,
                Attempt.status,
                Attempt.score,
                Attempt.percentage,
                Attempt.completed_at,
                Attempt.finalized_at,
            )
            .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
            .where(Attempt.user_id == user_id)
            .order_by(Attempt.started_at.desc(), Attempt.id)
        )
    ).all()
    return AdminUserDetailOut(
        **_item_from_row(row).model_dump(),
        attempts=[
            AdminAttemptHistoryItemOut(
                attempt_id=attempt.id,
                quiz_id=attempt.quiz_id,
                quiz_title=attempt.title,
                status=attempt.status.value,
                score=attempt.score,
                percentage=attempt.percentage,
                completed_at=attempt.completed_at,
                finalized_at=attempt.finalized_at,
            )
            for attempt in attempts
        ],
    )


async def update_student_status(
    session: AsyncSession,
    user_id: UUID,
    status: UserStatus,
    *,
    current_user_id: UUID,
) -> None:
    if user_id == current_user_id:
        raise ConflictError("Administrators cannot change their own account status.")
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or user.role != UserRole.STUDENT:
        raise NotFoundError("Student not found.")
    if user.status != status:
        user.status = status
        if status == UserStatus.INACTIVE:
            user.token_version += 1
    await session.commit()


async def delete_student(
    session: AsyncSession,
    user_id: UUID,
    *,
    current_user_id: UUID,
) -> None:
    if user_id == current_user_id:
        raise ConflictError("Administrators cannot delete their own account.")
    user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or user.role != UserRole.STUDENT:
        raise NotFoundError("Student not found.")
    has_attempts = await session.scalar(
        select(Attempt.id).where(Attempt.user_id == user_id).limit(1)
    )
    if has_attempts is not None:
        raise ConflictError("Student accounts with quiz attempts cannot be deleted.")
    await session.delete(user)
    await session.commit()
