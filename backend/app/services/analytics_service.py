from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models.attempt import Attempt
from app.models.enums import AttemptStatus, QuizStatus, UserRole
from app.models.quiz import Question, Quiz, QuizVersion
from app.models.user import User
from app.schemas.analytics import (
    AdminAttemptListItemOut,
    AdminAttemptListOut,
    AdminDashboardOut,
    AttemptsOverTimeOut,
    AverageQuizScoreOut,
    PassFailRatioOut,
    PopularCategoryOut,
    PopularQuizOut,
    RegistrationsOverTimeOut,
    StudentDashboardOut,
    StudentRecentAttemptOut,
)
from app.schemas.attempt import AttemptResultOut
from app.services.attempt_service import FINALIZED_STATUSES, get_attempt_result


async def get_student_dashboard(
    session: AsyncSession,
    student_id: UUID,
) -> StudentDashboardOut:
    passed = Attempt.percentage >= QuizVersion.passing_percentage
    stats = (
        await session.execute(
            select(
                func.count(Attempt.id).label("total_finalized_attempts"),
                func.count(func.distinct(Attempt.quiz_id)).label("distinct_quizzes_attempted"),
                func.count(Attempt.id).filter(passed).label("passed_count"),
                func.count(Attempt.id)
                .filter(Attempt.percentage < QuizVersion.passing_percentage)
                .label("failed_count"),
                func.round(func.avg(Attempt.percentage), 2).label("average_score"),
                func.max(Attempt.percentage).label("highest_score"),
                func.coalesce(
                    func.sum(
                        func.coalesce(Attempt.correct_count, 0)
                        + func.coalesce(Attempt.incorrect_count, 0)
                    ),
                    0,
                ).label("total_questions_answered"),
            )
            .select_from(Attempt)
            .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
            .where(
                Attempt.user_id == student_id,
                Attempt.status.in_(FINALIZED_STATUSES),
            )
        )
    ).one()
    recent_rows = (
        await session.execute(
            select(Attempt, QuizVersion)
            .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
            .where(
                Attempt.user_id == student_id,
                Attempt.status.in_(FINALIZED_STATUSES),
            )
            .order_by(Attempt.finalized_at.desc(), Attempt.id.desc())
            .limit(10)
        )
    ).all()
    return StudentDashboardOut(
        total_finalized_attempts=stats.total_finalized_attempts,
        distinct_quizzes_attempted=stats.distinct_quizzes_attempted,
        passed_count=stats.passed_count,
        failed_count=stats.failed_count,
        average_score=stats.average_score,
        highest_score=stats.highest_score,
        total_questions_answered=stats.total_questions_answered,
        recent_attempts=[
            StudentRecentAttemptOut(
                attempt_id=attempt.id,
                quiz_id=attempt.quiz_id,
                quiz_version_id=version.id,
                title=version.title,
                category_id=version.category_id,
                category_name=version.category_name,
                status=attempt.status,
                score=attempt.score,
                total_marks=attempt.total_marks,
                percentage=attempt.percentage,
                passed=attempt.percentage >= version.passing_percentage,
                finalized_at=attempt.finalized_at,
            )
            for attempt, version in recent_rows
        ],
    )


async def _count(
    session: AsyncSession,
    model: type[User] | type[Quiz] | type[Question],
    *criteria: ColumnElement[bool],
) -> int:
    result = await session.scalar(select(func.count()).select_from(model).where(*criteria))
    if result is None:
        raise RuntimeError("PostgreSQL did not return an analytics count.")
    return result


async def get_admin_dashboard(
    session: AsyncSession,
    *,
    days: int = 30,
) -> AdminDashboardOut:
    total_students = await _count(session, User, User.role == UserRole.STUDENT)
    total_quizzes = await _count(session, Quiz)
    published_quizzes = await _count(session, Quiz, Quiz.status == QuizStatus.PUBLISHED)
    draft_quizzes = await _count(session, Quiz, Quiz.status == QuizStatus.DRAFT)
    unpublished_quizzes = await _count(session, Quiz, Quiz.status == QuizStatus.UNPUBLISHED)
    total_questions = await _count(session, Question)

    passed = Attempt.percentage >= QuizVersion.passing_percentage
    attempt_stats = (
        await session.execute(
            select(
                func.count(Attempt.id).label("total_attempts"),
                func.round(func.avg(Attempt.percentage), 2).label("average_score"),
                func.count(Attempt.id).filter(passed).label("passed_attempts"),
                func.count(Attempt.id)
                .filter(Attempt.percentage < QuizVersion.passing_percentage)
                .label("failed_attempts"),
            )
            .select_from(Attempt)
            .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
            .where(Attempt.status.in_(FINALIZED_STATUSES))
        )
    ).one()

    now_utc = datetime.now(UTC)
    last_day = now_utc.date()
    first_day = last_day - timedelta(days=days - 1)
    end_day = last_day + timedelta(days=1)
    first_timestamp = datetime.combine(first_day, time.min, tzinfo=UTC)
    end_timestamp = datetime.combine(end_day, time.min, tzinfo=UTC)
    attempt_day = cast(func.timezone("UTC", Attempt.finalized_at), Date)
    attempts_by_day = (
        await session.execute(
            select(
                attempt_day.label("day"),
                func.count(Attempt.id).label("attempts_count"),
                func.round(func.avg(Attempt.percentage), 2).label("average_score"),
            )
            .where(
                Attempt.status.in_(FINALIZED_STATUSES),
                Attempt.finalized_at >= first_timestamp,
                Attempt.finalized_at < end_timestamp,
            )
            .group_by(attempt_day)
            .order_by(attempt_day)
        )
    ).all()
    attempt_day_values = {
        row.day: (row.attempts_count, row.average_score) for row in attempts_by_day
    }

    registration_day = cast(func.timezone("UTC", User.created_at), Date)
    registrations_by_day = (
        await session.execute(
            select(registration_day.label("day"), func.count(User.id).label("count"))
            .where(
                User.role == UserRole.STUDENT,
                User.created_at >= first_timestamp,
                User.created_at < end_timestamp,
            )
            .group_by(registration_day)
            .order_by(registration_day)
        )
    ).all()
    registration_day_values = {row.day: row.count for row in registrations_by_day}

    quiz_attempt_stats = (
        select(
            Attempt.quiz_id.label("quiz_id"),
            func.count(Attempt.id).label("attempts_count"),
            func.round(func.avg(Attempt.percentage), 2).label("average_score"),
        )
        .where(Attempt.status.in_(FINALIZED_STATUSES))
        .group_by(Attempt.quiz_id)
        .subquery()
    )
    quiz_score_rows = (
        await session.execute(
            select(
                Quiz.id,
                Quiz.title,
                func.coalesce(quiz_attempt_stats.c.attempts_count, 0).label("attempts_count"),
                quiz_attempt_stats.c.average_score,
            )
            .outerjoin(quiz_attempt_stats, quiz_attempt_stats.c.quiz_id == Quiz.id)
            .order_by(
                func.coalesce(quiz_attempt_stats.c.attempts_count, 0).desc(),
                Quiz.title,
                Quiz.id,
            )
        )
    ).all()
    average_quiz_scores = [
        AverageQuizScoreOut(
            quiz_id=row.id,
            title=row.title,
            attempts_count=row.attempts_count,
            average_score=row.average_score,
        )
        for row in quiz_score_rows
    ]
    popular_quizzes = [
        PopularQuizOut(
            quiz_id=row.id,
            title=row.title,
            attempts_count=row.attempts_count,
        )
        for row in quiz_score_rows
        if row.attempts_count > 0
    ][:10]

    category_popularity = (
        await session.execute(
            select(
                QuizVersion.category_id,
                QuizVersion.category_name,
                func.count(Attempt.id).label("attempts_count"),
            )
            .join(Attempt, Attempt.quiz_version_id == QuizVersion.id)
            .where(Attempt.status.in_(FINALIZED_STATUSES))
            .group_by(QuizVersion.category_id, QuizVersion.category_name)
            .order_by(
                func.count(Attempt.id).desc(),
                QuizVersion.category_name,
                QuizVersion.category_id,
            )
            .limit(10)
        )
    ).all()

    attempts_over_time = []
    registrations_over_time = []
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        attempts_count, average_score = attempt_day_values.get(day, (0, None))
        attempts_over_time.append(
            AttemptsOverTimeOut(
                day=day,
                attempts_count=attempts_count,
                average_score=average_score,
            )
        )
        registrations_over_time.append(
            RegistrationsOverTimeOut(
                day=day,
                registrations_count=registration_day_values.get(day, 0),
            )
        )

    return AdminDashboardOut(
        total_students=total_students,
        total_quizzes=total_quizzes,
        published_quizzes=published_quizzes,
        draft_quizzes=draft_quizzes,
        unpublished_quizzes=unpublished_quizzes,
        total_questions=total_questions,
        total_attempts=attempt_stats.total_attempts,
        average_score=attempt_stats.average_score,
        passed_attempts=attempt_stats.passed_attempts,
        failed_attempts=attempt_stats.failed_attempts,
        attempts_over_time=attempts_over_time,
        registrations_over_time=registrations_over_time,
        average_quiz_scores=average_quiz_scores,
        pass_fail_ratio=PassFailRatioOut(
            passed_count=attempt_stats.passed_attempts,
            failed_count=attempt_stats.failed_attempts,
        ),
        most_popular_quizzes=popular_quizzes,
        most_popular_categories=[
            PopularCategoryOut(
                category_id=row.category_id,
                category_name=row.category_name,
                attempts_count=row.attempts_count,
            )
            for row in category_popularity
        ],
    )


async def list_admin_attempts(
    session: AsyncSession,
    *,
    quiz_id: UUID | None = None,
    user_id: UUID | None = None,
    status: AttemptStatus | None = None,
    passed_filter: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> AdminAttemptListOut:
    criteria = []
    if quiz_id is not None:
        criteria.append(Attempt.quiz_id == quiz_id)
    if user_id is not None:
        criteria.append(Attempt.user_id == user_id)
    if status is not None:
        criteria.append(Attempt.status == status)
    if passed_filter is True:
        criteria.append(Attempt.percentage >= QuizVersion.passing_percentage)
    elif passed_filter is False:
        criteria.append(Attempt.percentage < QuizVersion.passing_percentage)

    count = await session.scalar(
        select(func.count(Attempt.id))
        .select_from(Attempt)
        .join(User, User.id == Attempt.user_id)
        .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
        .where(*criteria)
    )
    if count is None:
        raise RuntimeError("PostgreSQL did not return the admin attempt count.")

    rows = (
        await session.execute(
            select(Attempt, User, QuizVersion)
            .join(User, User.id == Attempt.user_id)
            .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
            .where(*criteria)
            .order_by(Attempt.started_at.desc(), Attempt.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return AdminAttemptListOut(
        items=[
            AdminAttemptListItemOut(
                attempt_id=attempt.id,
                user_id=user.id,
                user_name=user.name,
                user_email=user.email,
                quiz_id=attempt.quiz_id,
                quiz_version_id=version.id,
                title=version.title,
                status=attempt.status,
                score=attempt.score,
                total_marks=attempt.total_marks,
                percentage=attempt.percentage,
                passed=(
                    None
                    if attempt.percentage is None
                    else attempt.percentage >= version.passing_percentage
                ),
                started_at=attempt.started_at,
                completed_at=attempt.completed_at,
                finalized_at=attempt.finalized_at,
            )
            for attempt, user, version in rows
        ],
        total=count,
        page=page,
        page_size=page_size,
    )


async def get_admin_attempt_detail(
    session: AsyncSession,
    admin: User,
    attempt_id: UUID,
) -> AttemptResultOut:
    return await get_attempt_result(session, admin, attempt_id)
