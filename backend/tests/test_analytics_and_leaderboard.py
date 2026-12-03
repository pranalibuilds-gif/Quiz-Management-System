from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.attempt import Attempt
from app.models.category import Category
from app.models.enums import (
    AttemptStatus,
    Difficulty,
    QuizStatus,
    UserRole,
    UserStatus,
)
from app.models.quiz import Question, Quiz, QuizVersion
from app.models.user import User


async def create_user(
    session: AsyncSession,
    app,
    *,
    name: str,
    role: UserRole = UserRole.STUDENT,
    status: UserStatus = UserStatus.ACTIVE,
    user_id: UUID | None = None,
) -> tuple[User, dict[str, str]]:
    user = User(
        id=user_id or uuid4(),
        name=name,
        email=f"{uuid4().hex}@example.com",
        password_hash=await run_in_threadpool(hash_password, "unused-test-password"),
        role=role,
        status=status,
    )
    session.add(user)
    await session.commit()
    token, _ = create_access_token(
        app.state.settings,
        user.id,
        user.role,
        user.token_version,
    )
    return user, {"Authorization": f"Bearer {token}"}


async def create_category(session: AsyncSession, name: str) -> Category:
    category = Category(name=f"{name}-{uuid4().hex[:6]}")
    session.add(category)
    await session.flush()
    return category


def question_snapshot() -> dict:
    question_id = uuid4()
    correct_option_id = uuid4()
    wrong_option_id = uuid4()
    return {
        "question_id": question_id,
        "correct_option_id": correct_option_id,
        "wrong_option_id": wrong_option_id,
        "snapshot": {
            "questions": [
                {
                    "id": str(question_id),
                    "question_text": "Snapshot question",
                    "marks": 100,
                    "explanation": "Snapshot explanation",
                    "difficulty": Difficulty.MEDIUM.value,
                    "order_index": 1,
                    "options": [
                        {
                            "id": str(correct_option_id),
                            "option_text": "Correct",
                            "is_correct": True,
                            "order_index": 1,
                        },
                        {
                            "id": str(wrong_option_id),
                            "option_text": "Incorrect",
                            "is_correct": False,
                            "order_index": 2,
                        },
                    ],
                }
            ]
        },
    }


async def create_quiz(
    session: AsyncSession,
    category: Category,
    *,
    title: str,
    status: QuizStatus,
    passing_percentage: Decimal = Decimal("70.00"),
    with_question: bool = True,
) -> tuple[Quiz, QuizVersion | None]:
    quiz = Quiz(
        title=title,
        description="Analytics fixture",
        category_id=category.id,
        difficulty=Difficulty.MEDIUM,
        duration_minutes=20,
        passing_percentage=passing_percentage,
        max_attempts=3,
        status=status,
    )
    session.add(quiz)
    await session.flush()
    if not with_question:
        await session.commit()
        return quiz, None

    snapshot = question_snapshot()
    version = QuizVersion(
        quiz_id=quiz.id,
        version_number=1,
        title=quiz.title,
        description=quiz.description,
        category_id=category.id,
        category_name=category.name,
        difficulty=quiz.difficulty,
        duration_minutes=quiz.duration_minutes,
        passing_percentage=quiz.passing_percentage,
        max_attempts=quiz.max_attempts,
        questions_snapshot=snapshot["snapshot"],
    )
    session.add(version)
    session.add(
        Question(
            id=snapshot["question_id"],
            quiz_id=quiz.id,
            question_text="Snapshot question",
            marks=100,
            explanation="Snapshot explanation",
            difficulty=Difficulty.MEDIUM,
            order_index=1,
        )
    )
    await session.flush()
    quiz.current_version_id = version.id
    await session.commit()
    return quiz, version


async def add_quiz_version(
    session: AsyncSession,
    quiz: Quiz,
    category: Category,
    *,
    version_number: int,
) -> QuizVersion:
    snapshot = question_snapshot()
    version = QuizVersion(
        quiz_id=quiz.id,
        version_number=version_number,
        title=quiz.title,
        description=quiz.description,
        category_id=category.id,
        category_name=category.name,
        difficulty=quiz.difficulty,
        duration_minutes=quiz.duration_minutes,
        passing_percentage=quiz.passing_percentage,
        max_attempts=quiz.max_attempts,
        questions_snapshot=snapshot["snapshot"],
    )
    session.add(version)
    await session.flush()
    quiz.category_id = category.id
    quiz.current_version_id = version.id
    quiz.status = QuizStatus.UNPUBLISHED
    await session.commit()
    return version


async def add_attempt(
    session: AsyncSession,
    user: User,
    quiz: Quiz,
    version: QuizVersion,
    *,
    percentage: int,
    finalized_at: datetime,
    status: AttemptStatus = AttemptStatus.COMPLETED,
    completed_at: datetime | None = None,
    correct_count: int = 1,
    incorrect_count: int = 0,
) -> Attempt:
    snapshot_question = version.questions_snapshot["questions"][0]
    question_id = snapshot_question["id"]
    options = snapshot_question["options"]
    if completed_at is None:
        completed_at = finalized_at - timedelta(seconds=1)
    expires_at = (
        completed_at if status == AttemptStatus.EXPIRED else completed_at + timedelta(minutes=20)
    )
    attempt = Attempt(
        quiz_id=quiz.id,
        quiz_version_id=version.id,
        user_id=user.id,
        status=status,
        question_order=[question_id],
        option_orders={question_id: [option["id"] for option in options]},
        score=percentage,
        total_marks=100,
        percentage=Decimal(percentage).quantize(Decimal("0.01")),
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        unanswered_count=0,
        started_at=expires_at - timedelta(minutes=20),
        expires_at=expires_at,
        completed_at=completed_at,
        finalized_at=finalized_at,
    )
    if status == AttemptStatus.IN_PROGRESS:
        attempt.score = None
        attempt.percentage = None
        attempt.correct_count = None
        attempt.incorrect_count = None
        attempt.unanswered_count = None
        attempt.completed_at = None
        attempt.finalized_at = None
    session.add(attempt)
    await session.commit()
    return attempt


@pytest.mark.asyncio
async def test_empty_dashboards_and_leaderboard_are_safe_and_role_scoped(
    app,
    client,
    db_session,
) -> None:
    _, student_headers = await create_user(db_session, app, name="Empty Student")
    _, admin_headers = await create_user(
        db_session,
        app,
        name="Empty Admin",
        role=UserRole.ADMIN,
    )

    student_dashboard = await client.get("/api/student/dashboard", headers=student_headers)
    assert student_dashboard.status_code == 200, student_dashboard.text
    assert student_dashboard.json() == {
        "total_finalized_attempts": 0,
        "distinct_quizzes_attempted": 0,
        "passed_count": 0,
        "failed_count": 0,
        "average_score": None,
        "highest_score": None,
        "total_questions_answered": 0,
        "recent_attempts": [],
    }

    admin_dashboard = await client.get("/api/admin/dashboard", headers=admin_headers)
    assert admin_dashboard.status_code == 200, admin_dashboard.text
    dashboard = admin_dashboard.json()
    assert dashboard["total_students"] == 1
    assert dashboard["total_quizzes"] == 0
    assert dashboard["total_questions"] == 0
    assert dashboard["total_attempts"] == 0
    assert dashboard["average_score"] is None
    assert dashboard["pass_fail_ratio"] == {"passed_count": 0, "failed_count": 0}
    assert len(dashboard["attempts_over_time"]) == 30
    assert all(point["attempts_count"] == 0 for point in dashboard["attempts_over_time"])
    assert all(point["average_score"] is None for point in dashboard["attempts_over_time"])
    assert sum(point["registrations_count"] for point in dashboard["registrations_over_time"]) == 1

    leaderboard = await client.get("/api/leaderboard", headers=student_headers)
    assert leaderboard.status_code == 200, leaderboard.text
    assert leaderboard.json()["entries"] == []
    assert leaderboard.json()["current_user_entry"] is None
    assert leaderboard.json()["scope"] == "OVERALL"

    assert (await client.get("/api/admin/dashboard", headers=student_headers)).status_code == 403
    assert (await client.get("/api/student/dashboard", headers=admin_headers)).status_code == 403


@pytest.mark.asyncio
async def test_student_admin_analytics_filters_and_snapshot_category_leaderboards(
    app,
    client,
    db_session,
) -> None:
    category_a = await create_category(db_session, "Category A")
    category_b = await create_category(db_session, "Category B")
    shared_quiz, shared_v1 = await create_quiz(
        db_session,
        category_a,
        title="Versioned quiz",
        status=QuizStatus.PUBLISHED,
    )
    other_quiz, other_version = await create_quiz(
        db_session,
        category_a,
        title="Other quiz",
        status=QuizStatus.PUBLISHED,
    )
    await create_quiz(
        db_session,
        category_a,
        title="Draft quiz",
        status=QuizStatus.DRAFT,
        with_question=False,
    )
    shared_v2 = await add_quiz_version(
        db_session,
        shared_quiz,
        category_b,
        version_number=2,
    )

    user_a, student_headers = await create_user(db_session, app, name="Best Scores")
    user_b, _ = await create_user(db_session, app, name="Later Tie")
    user_c, _ = await create_user(db_session, app, name="Earlier Tie")
    user_e, _ = await create_user(
        db_session,
        app,
        name="UUID First",
        user_id=UUID("00000000-0000-0000-0000-000000000001"),
    )
    user_f, _ = await create_user(
        db_session,
        app,
        name="UUID Second",
        user_id=UUID("00000000-0000-0000-0000-000000000002"),
    )
    user_g, user_g_headers = await create_user(db_session, app, name="Moved Category")
    inactive, _ = await create_user(
        db_session,
        app,
        name="Inactive Leader",
        status=UserStatus.INACTIVE,
    )
    _, admin_headers = await create_user(
        db_session,
        app,
        name="Analytics Admin",
        role=UserRole.ADMIN,
    )

    now = datetime.now(UTC).replace(microsecond=0)
    failed_attempt = await add_attempt(
        db_session,
        user_a,
        shared_quiz,
        shared_v1,
        percentage=40,
        finalized_at=now - timedelta(days=1),
    )
    expired_best = await add_attempt(
        db_session,
        user_a,
        shared_quiz,
        shared_v1,
        percentage=80,
        status=AttemptStatus.EXPIRED,
        finalized_at=now - timedelta(days=3),
    )
    await add_attempt(
        db_session,
        user_a,
        other_quiz,
        other_version,
        percentage=100,
        finalized_at=now - timedelta(days=4),
    )
    await add_attempt(
        db_session,
        user_b,
        other_quiz,
        other_version,
        percentage=90,
        finalized_at=now - timedelta(days=2),
    )
    await add_attempt(
        db_session,
        user_c,
        other_quiz,
        other_version,
        percentage=90,
        finalized_at=now - timedelta(days=5),
    )
    await add_attempt(
        db_session,
        user_e,
        other_quiz,
        other_version,
        percentage=80,
        finalized_at=now - timedelta(days=6),
    )
    await add_attempt(
        db_session,
        user_f,
        other_quiz,
        other_version,
        percentage=80,
        finalized_at=now - timedelta(days=6),
    )
    await add_attempt(
        db_session,
        inactive,
        shared_quiz,
        shared_v2,
        percentage=100,
        finalized_at=now - timedelta(days=1),
    )
    await add_attempt(
        db_session,
        user_g,
        shared_quiz,
        shared_v2,
        percentage=75,
        status=AttemptStatus.EXPIRED,
        finalized_at=now - timedelta(days=7),
    )
    await add_attempt(
        db_session,
        user_a,
        shared_quiz,
        shared_v2,
        percentage=0,
        status=AttemptStatus.IN_PROGRESS,
        finalized_at=now,
    )

    student_dashboard = await client.get("/api/student/dashboard", headers=student_headers)
    assert student_dashboard.status_code == 200, student_dashboard.text
    student_metrics = student_dashboard.json()
    assert student_metrics["total_finalized_attempts"] == 3
    assert student_metrics["distinct_quizzes_attempted"] == 2
    assert student_metrics["passed_count"] == 2
    assert student_metrics["failed_count"] == 1
    assert student_metrics["average_score"] == "73.33"
    assert student_metrics["highest_score"] == "100.00"
    assert len(student_metrics["recent_attempts"]) == 3
    assert student_metrics["recent_attempts"][0]["attempt_id"] == str(failed_attempt.id)

    admin_dashboard = await client.get("/api/admin/dashboard", headers=admin_headers)
    assert admin_dashboard.status_code == 200, admin_dashboard.text
    metrics = admin_dashboard.json()
    assert metrics["total_students"] == 7
    assert metrics["total_quizzes"] == 3
    assert metrics["published_quizzes"] == 1
    assert metrics["draft_quizzes"] == 1
    assert metrics["unpublished_quizzes"] == 1
    assert metrics["total_questions"] == 2
    assert metrics["total_attempts"] == 9
    assert metrics["passed_attempts"] == 8
    assert metrics["failed_attempts"] == 1
    assert metrics["average_score"] == "81.67"
    assert metrics["pass_fail_ratio"] == {"passed_count": 8, "failed_count": 1}
    assert sum(point["attempts_count"] for point in metrics["attempts_over_time"]) == 9
    assert sum(point["registrations_count"] for point in metrics["registrations_over_time"]) == 7
    quiz_scores = {item["quiz_id"]: item for item in metrics["average_quiz_scores"]}
    assert quiz_scores[str(shared_quiz.id)]["attempts_count"] == 4
    assert quiz_scores[str(shared_quiz.id)]["average_score"] == "73.75"
    assert quiz_scores[str(other_quiz.id)]["attempts_count"] == 5
    assert quiz_scores[str(other_quiz.id)]["average_score"] == "88.00"
    categories = {item["category_id"]: item for item in metrics["most_popular_categories"]}
    assert categories[str(category_a.id)]["attempts_count"] == 7
    assert categories[str(category_b.id)]["attempts_count"] == 2
    assert metrics["most_popular_quizzes"][0]["quiz_id"] == str(other_quiz.id)

    attempts = await client.get(
        "/api/admin/attempts",
        params={"quiz_id": str(shared_quiz.id), "status": "EXPIRED"},
        headers=admin_headers,
    )
    assert attempts.status_code == 200, attempts.text
    assert attempts.json()["total"] == 2
    passed_attempts = await client.get(
        "/api/admin/attempts",
        params={"passed": "true"},
        headers=admin_headers,
    )
    assert passed_attempts.status_code == 200, passed_attempts.text
    assert passed_attempts.json()["total"] == 8
    user_attempts = await client.get(
        "/api/admin/attempts",
        params={
            "quiz_id": str(shared_quiz.id),
            "user_id": str(user_a.id),
            "status": "COMPLETED",
        },
        headers=admin_headers,
    )
    assert user_attempts.status_code == 200, user_attempts.text
    assert user_attempts.json()["total"] == 1
    failed_only = await client.get(
        "/api/admin/attempts",
        params={"passed": "false"},
        headers=admin_headers,
    )
    assert failed_only.status_code == 200, failed_only.text
    assert failed_only.json()["total"] == 1
    assert (await client.get("/api/admin/attempts", headers=student_headers)).status_code == 403
    detail = await client.get(
        f"/api/admin/attempts/{expired_best.id}",
        headers=admin_headers,
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["status"] == "EXPIRED"
    assert detail.json()["quiz_version_id"] == str(shared_v1.id)
    assert detail.json()["questions"][0]["explanation"] == "Snapshot explanation"
    assert (
        await client.get(
            f"/api/admin/attempts/{expired_best.id}",
            headers=student_headers,
        )
    ).status_code == 403

    overall = await client.get(
        "/api/leaderboard",
        params={"scope": "OVERALL", "limit": 2},
        headers=student_headers,
    )
    assert overall.status_code == 200, overall.text
    overall_data = overall.json()
    assert [entry["user_id"] for entry in overall_data["entries"]] == [
        str(user_a.id),
        str(user_c.id),
    ]
    assert overall_data["entries"][0]["average_score"] == "90.00"
    assert overall_data["entries"][0]["quizzes_completed"] == 2
    assert overall_data["current_user_entry"]["user_id"] == str(user_a.id)

    outside_top = await client.get(
        "/api/leaderboard",
        params={"scope": "OVERALL", "limit": 2},
        headers=user_g_headers,
    )
    assert outside_top.status_code == 200, outside_top.text
    assert len(outside_top.json()["entries"]) == 2
    assert outside_top.json()["current_user_entry"]["user_id"] == str(user_g.id)
    assert outside_top.json()["current_user_entry"]["rank"] == 6

    tie_breakers = await client.get(
        "/api/leaderboard",
        params={"scope": "OVERALL", "limit": 10},
        headers=student_headers,
    )
    assert tie_breakers.status_code == 200, tie_breakers.text
    ranked_users = [entry["user_id"] for entry in tie_breakers.json()["entries"]]
    assert ranked_users == [
        str(user_a.id),
        str(user_c.id),
        str(user_b.id),
        str(user_e.id),
        str(user_f.id),
        str(user_g.id),
    ]
    assert all(entry["user_id"] != str(inactive.id) for entry in tie_breakers.json()["entries"])

    category_a_board = await client.get(
        "/api/leaderboard",
        params={"scope": "CATEGORY", "category_id": str(category_a.id)},
        headers=student_headers,
    )
    assert category_a_board.status_code == 200, category_a_board.text
    assert str(user_a.id) in [entry["user_id"] for entry in category_a_board.json()["entries"]]
    category_b_board = await client.get(
        "/api/leaderboard",
        params={"scope": "CATEGORY", "category_id": str(category_b.id)},
        headers=student_headers,
    )
    assert category_b_board.status_code == 200, category_b_board.text
    assert [entry["user_id"] for entry in category_b_board.json()["entries"]] == [str(user_g.id)]
    missing_category = await client.get(
        "/api/leaderboard",
        params={"scope": "CATEGORY"},
        headers=student_headers,
    )
    assert missing_category.status_code == 400


@pytest.mark.asyncio
async def test_monthly_and_weekly_leaderboards_use_utc_finalized_at_windows(
    app,
    client,
    db_session,
) -> None:
    monthly_user, monthly_headers = await create_user(db_session, app, name="Monthly UTC")
    weekly_user, weekly_headers = await create_user(db_session, app, name="Weekly UTC")
    category = await create_category(db_session, "UTC")
    monthly_quiz, monthly_version = await create_quiz(
        db_session,
        category,
        title="Monthly quiz",
        status=QuizStatus.UNPUBLISHED,
    )
    monthly_outside_quiz, monthly_outside_version = await create_quiz(
        db_session,
        category,
        title="Previous month quiz",
        status=QuizStatus.UNPUBLISHED,
    )
    weekly_quiz, weekly_version = await create_quiz(
        db_session,
        category,
        title="Weekly quiz",
        status=QuizStatus.UNPUBLISHED,
    )
    weekly_outside_quiz, weekly_outside_version = await create_quiz(
        db_session,
        category,
        title="Previous week quiz",
        status=QuizStatus.UNPUBLISHED,
    )
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    next_month_start = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    week_start = (now - timedelta(days=now.weekday())).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    await add_attempt(
        db_session,
        monthly_user,
        monthly_quiz,
        monthly_version,
        percentage=80,
        status=AttemptStatus.EXPIRED,
        completed_at=month_start - timedelta(seconds=1),
        finalized_at=month_start + timedelta(seconds=1),
    )
    await add_attempt(
        db_session,
        monthly_user,
        monthly_outside_quiz,
        monthly_outside_version,
        percentage=100,
        completed_at=month_start - timedelta(seconds=2),
        finalized_at=month_start - timedelta(seconds=1),
    )
    await add_attempt(
        db_session,
        weekly_user,
        weekly_quiz,
        weekly_version,
        percentage=90,
        completed_at=week_start - timedelta(seconds=1),
        finalized_at=week_start + timedelta(seconds=1),
    )
    await add_attempt(
        db_session,
        weekly_user,
        weekly_outside_quiz,
        weekly_outside_version,
        percentage=100,
        completed_at=week_start - timedelta(seconds=2),
        finalized_at=week_start - timedelta(seconds=1),
    )

    monthly = await client.get(
        "/api/leaderboard",
        params={"scope": "MONTHLY"},
        headers=monthly_headers,
    )
    assert monthly.status_code == 200, monthly.text
    monthly_data = monthly.json()
    assert monthly_data["window_start_utc"] == month_start.isoformat().replace("+00:00", "Z")
    assert monthly_data["window_end_utc"] == next_month_start.isoformat().replace("+00:00", "Z")
    assert monthly_data["current_user_entry"]["quizzes_completed"] == 1
    assert monthly_data["current_user_entry"]["average_score"] == "80.00"

    weekly = await client.get(
        "/api/leaderboard",
        params={"scope": "WEEKLY"},
        headers=weekly_headers,
    )
    assert weekly.status_code == 200, weekly.text
    weekly_data = weekly.json()
    assert weekly_data["window_start_utc"] == week_start.isoformat().replace("+00:00", "Z")
    assert weekly_data["current_user_entry"]["quizzes_completed"] == 1
    assert weekly_data["current_user_entry"]["average_score"] == "90.00"
