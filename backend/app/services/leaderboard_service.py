from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.models.attempt import Attempt
from app.models.category import Category
from app.models.enums import UserRole, UserStatus
from app.models.quiz import QuizVersion
from app.models.user import User
from app.schemas.leaderboard import (
    LeaderboardEntryOut,
    LeaderboardOut,
    LeaderboardScope,
)
from app.services.attempt_service import FINALIZED_STATUSES


def _utc_window(scope: LeaderboardScope) -> tuple[datetime | None, datetime | None]:
    now_utc = datetime.now(UTC)
    if scope == LeaderboardScope.MONTHLY:
        month_start = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        next_month_start = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        return month_start, next_month_start
    if scope == LeaderboardScope.WEEKLY:
        week_start = (now_utc - timedelta(days=now_utc.weekday())).replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )
        return week_start, week_start + timedelta(days=7)
    return None, None


async def get_leaderboard(
    session: AsyncSession,
    scope: LeaderboardScope,
    *,
    category_id: UUID | None = None,
    limit: int = 50,
    current_user_id: UUID | None = None,
) -> LeaderboardOut:
    if limit < 1 or limit > 100:
        raise ValidationError("Leaderboard limit must be between 1 and 100.")
    if scope == LeaderboardScope.CATEGORY:
        if category_id is None:
            raise ValidationError("A category_id is required for the CATEGORY leaderboard.")
        category_exists = await session.scalar(
            select(Category.id).where(Category.id == category_id)
        )
        if category_exists is None:
            raise NotFoundError("Category not found.")
    elif category_id is not None:
        raise ValidationError("category_id is only valid for the CATEGORY leaderboard.")

    window_start, window_end = _utc_window(scope)
    criteria = [
        Attempt.status.in_(FINALIZED_STATUSES),
        Attempt.percentage.is_not(None),
        User.status == UserStatus.ACTIVE,
        User.role == UserRole.STUDENT,
    ]
    if scope == LeaderboardScope.CATEGORY:
        criteria.append(QuizVersion.category_id == category_id)
    if window_start is not None:
        criteria.extend(
            [
                Attempt.finalized_at >= window_start,
                Attempt.finalized_at < window_end,
            ]
        )

    scoped_attempts = (
        select(
            Attempt.user_id.label("user_id"),
            User.name.label("user_name"),
            Attempt.quiz_id.label("quiz_id"),
            Attempt.percentage.label("percentage"),
            Attempt.completed_at.label("completed_at"),
            Attempt.finalized_at.label("finalized_at"),
            Attempt.id.label("attempt_id"),
        )
        .join(User, User.id == Attempt.user_id)
        .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
        .where(*criteria)
        .cte("scoped_attempts")
    )
    attempts_per_quiz = select(
        scoped_attempts.c.user_id,
        scoped_attempts.c.user_name,
        scoped_attempts.c.quiz_id,
        scoped_attempts.c.percentage,
        scoped_attempts.c.completed_at,
        scoped_attempts.c.finalized_at,
        func.row_number()
        .over(
            partition_by=(scoped_attempts.c.user_id, scoped_attempts.c.quiz_id),
            order_by=(
                scoped_attempts.c.percentage.desc(),
                scoped_attempts.c.completed_at.asc(),
                scoped_attempts.c.finalized_at.asc(),
                scoped_attempts.c.attempt_id.asc(),
            ),
        )
        .label("best_attempt_number"),
    ).cte("attempts_per_quiz")
    best_attempts = (
        select(
            attempts_per_quiz.c.user_id,
            attempts_per_quiz.c.user_name,
            attempts_per_quiz.c.quiz_id,
            attempts_per_quiz.c.percentage,
            attempts_per_quiz.c.finalized_at,
        )
        .where(attempts_per_quiz.c.best_attempt_number == 1)
        .cte("best_attempts")
    )
    student_totals = (
        select(
            best_attempts.c.user_id,
            best_attempts.c.user_name,
            func.round(func.avg(best_attempts.c.percentage), 2).label("average_score"),
            func.count().label("quizzes_completed"),
            func.max(best_attempts.c.finalized_at).label("latest_best_finalized_at"),
        )
        .group_by(best_attempts.c.user_id, best_attempts.c.user_name)
        .cte("student_totals")
    )
    ranked_students = select(
        student_totals.c.user_id,
        student_totals.c.user_name,
        student_totals.c.average_score,
        student_totals.c.quizzes_completed,
        student_totals.c.latest_best_finalized_at,
        func.row_number()
        .over(
            order_by=(
                student_totals.c.average_score.desc(),
                student_totals.c.quizzes_completed.desc(),
                student_totals.c.latest_best_finalized_at.asc(),
                student_totals.c.user_id.asc(),
            )
        )
        .label("rank"),
    ).cte("ranked_students")
    selected_rows = (
        await session.execute(
            select(ranked_students)
            .where(
                or_(
                    ranked_students.c.rank <= limit,
                    ranked_students.c.user_id == current_user_id,
                )
            )
            .order_by(ranked_students.c.rank)
        )
    ).all()
    entries: list[LeaderboardEntryOut] = []
    current_user_entry = None
    for row in selected_rows:
        entry = LeaderboardEntryOut(
            rank=row.rank,
            user_id=row.user_id,
            user_name=row.user_name,
            average_score=row.average_score,
            quizzes_completed=row.quizzes_completed,
            latest_best_finalized_at=row.latest_best_finalized_at,
        )
        if row.rank <= limit:
            entries.append(entry)
        if row.user_id == current_user_id:
            current_user_entry = entry

    return LeaderboardOut(
        scope=scope,
        category_id=category_id if scope == LeaderboardScope.CATEGORY else None,
        window_start_utc=window_start,
        window_end_utc=window_end,
        entries=entries,
        current_user_entry=current_user_entry,
    )
