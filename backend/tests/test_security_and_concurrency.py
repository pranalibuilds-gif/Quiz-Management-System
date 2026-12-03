import asyncio
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.concurrency import run_in_threadpool
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.seed_demo import seed_demo_data
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.attempt import Attempt
from app.models.category import Category
from app.models.enums import AttemptStatus, Difficulty, QuizStatus, UserRole, UserStatus
from app.models.quiz import Quiz, QuizVersion
from app.models.user import User

DEMO_PASSWORD = "Phase6-Demo-Password!"


@pytest.mark.asyncio
async def test_sliding_window_limiter_is_atomic_under_concurrent_requests() -> None:
    limiter = SlidingWindowRateLimiter()
    results = await asyncio.gather(
        *(limiter.check("127.0.0.1:/api/auth/login", 3) for _ in range(6))
    )

    assert sum(result is None for result in results) == 3
    assert all(result is None or result > 0 for result in results)


@pytest.mark.asyncio
async def test_security_headers_and_cors_preflight_without_database() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost/test",
        jwt_secret_key=SecretStr("pytest-jwt-secret-that-is-long-enough-for-tests"),
        enable_sweeper=False,
    )
    application = create_app(settings)
    second_application = create_app(settings)
    assert application.state.auth_rate_limiter is not second_application.state.auth_rate_limiter
    try:
        async with AsyncClient(
            transport=ASGITransport(app=application),
            base_url="http://testserver",
        ) as client:
            response = await client.options(
                "/api/auth/login",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
    finally:
        await application.state.db_engine.dispose()
        await second_application.state.db_engine.dispose()

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"]
    assert response.headers["cache-control"] == "no-store"


async def create_student(
    session: AsyncSession,
    app,
    *,
    email: str | None = None,
) -> tuple[User, dict[str, str]]:
    student = User(
        name="Concurrency Student",
        email=email or f"{uuid4().hex}@example.com",
        password_hash="unused-test-password-hash",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(student)
    await session.commit()
    token, _ = create_access_token(
        app.state.settings,
        student.id,
        student.role,
        student.token_version,
    )
    return student, {"Authorization": f"Bearer {token}"}


async def create_admin(session: AsyncSession, app) -> tuple[User, dict[str, str]]:
    admin = User(
        name="Phase 6 Admin",
        email=f"{uuid4().hex}@admin.example.com",
        password_hash=await run_in_threadpool(hash_password, "unused-admin-password"),
        role=UserRole.ADMIN,
        status=UserStatus.ACTIVE,
    )
    session.add(admin)
    await session.commit()
    token, _ = create_access_token(
        app.state.settings,
        admin.id,
        admin.role,
        admin.token_version,
    )
    return admin, {"Authorization": f"Bearer {token}"}


async def create_published_quiz(
    session: AsyncSession,
    *,
    max_attempts: int = 2,
) -> tuple[Quiz, dict[UUID, UUID]]:
    category = Category(name=f"Concurrency {uuid4().hex[:8]}")
    session.add(category)
    await session.flush()
    quiz = Quiz(
        title=f"Concurrency Quiz {uuid4().hex[:8]}",
        category_id=category.id,
        difficulty=Difficulty.MEDIUM,
        duration_minutes=20,
        passing_percentage=Decimal("70.00"),
        max_attempts=max_attempts,
        status=QuizStatus.DRAFT,
    )
    session.add(quiz)
    await session.flush()

    snapshot_questions = []
    correct_options = {}
    for index in range(2):
        question_id = uuid4()
        correct_option_id = uuid4()
        wrong_option_id = uuid4()
        snapshot_questions.append(
            {
                "id": str(question_id),
                "question_text": f"Question {index + 1}",
                "marks": 5,
                "explanation": "Review explanation.",
                "difficulty": Difficulty.MEDIUM.value,
                "order_index": index + 1,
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
        )
        correct_options[question_id] = correct_option_id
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
        questions_snapshot={"questions": snapshot_questions},
    )
    session.add(version)
    await session.flush()
    quiz.current_version_id = version.id
    quiz.status = QuizStatus.PUBLISHED
    await session.commit()
    return quiz, correct_options


@pytest.mark.asyncio
async def test_concurrent_start_returns_one_attempt(app, client, db_session) -> None:
    student, headers = await create_student(db_session, app)
    quiz, _ = await create_published_quiz(db_session, max_attempts=1)

    responses = await asyncio.gather(
        client.post(f"/api/quizzes/{quiz.id}/start", headers=headers),
        client.post(f"/api/quizzes/{quiz.id}/start", headers=headers),
    )

    assert [response.status_code for response in responses] == [200, 200]
    attempt_ids = {response.json()["attempt_id"] for response in responses}
    assert len(attempt_ids) == 1
    attempt_count = await db_session.scalar(
        select(func.count(Attempt.id)).where(
            Attempt.user_id == student.id,
            Attempt.quiz_id == quiz.id,
        )
    )
    assert attempt_count == 1


@pytest.mark.asyncio
async def test_answer_and_submit_race_has_stable_grade(app, client, db_session) -> None:
    student, headers = await create_student(db_session, app)
    quiz, correct_options = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attempt_id"]
    question_id = UUID(started.json()["questions"][0]["id"])
    answer_payload = {
        "question_id": str(question_id),
        "selected_option_id": str(correct_options[question_id]),
    }

    first_answer = await client.put(
        f"/api/attempts/{attempt_id}/answers",
        headers=headers,
        json=answer_payload,
    )
    assert first_answer.status_code == 204, first_answer.text
    answer_response, submit_response = await asyncio.gather(
        client.put(
            f"/api/attempts/{attempt_id}/answers",
            headers=headers,
            json=answer_payload,
        ),
        client.post(f"/api/attempts/{attempt_id}/submit", headers=headers),
    )

    assert answer_response.status_code in {204, 409}
    assert submit_response.status_code == 200, submit_response.text
    assert submit_response.json()["score"] == 5
    attempt = await db_session.scalar(select(Attempt).where(Attempt.id == UUID(attempt_id)))
    assert attempt is not None
    assert attempt.status == AttemptStatus.COMPLETED
    assert attempt.score == 5
    assert attempt.finalized_at is not None


@pytest.mark.asyncio
async def test_students_cannot_read_answer_or_submit_other_attempt(
    app,
    client,
    db_session,
) -> None:
    _, owner_headers = await create_student(db_session, app)
    _, other_headers = await create_student(db_session, app)
    quiz, correct_options = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=owner_headers)
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attempt_id"]
    question_id = UUID(started.json()["questions"][0]["id"])

    read_response, answer_response, submit_response = await asyncio.gather(
        client.get(f"/api/attempts/{attempt_id}/active", headers=other_headers),
        client.put(
            f"/api/attempts/{attempt_id}/answers",
            headers=other_headers,
            json={
                "question_id": str(question_id),
                "selected_option_id": str(correct_options[question_id]),
            },
        ),
        client.post(f"/api/attempts/{attempt_id}/submit", headers=other_headers),
    )

    assert read_response.status_code in {403, 404}
    assert answer_response.status_code in {403, 404}
    assert submit_response.status_code in {403, 404}


@pytest.mark.asyncio
async def test_deactivated_student_cannot_continue_active_attempt(
    app,
    client,
    db_session,
) -> None:
    student, student_headers = await create_student(db_session, app)
    _, admin_headers = await create_admin(db_session, app)
    quiz, _ = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=student_headers)
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attempt_id"]

    deactivated = await client.patch(
        f"/api/users/{student.id}/status",
        headers=admin_headers,
        json={"status": "INACTIVE"},
    )
    assert deactivated.status_code == 204, deactivated.text
    response = await client.post(
        f"/api/attempts/{attempt_id}/submit",
        headers=student_headers,
    )
    assert response.status_code in {401, 403}


@pytest.mark.asyncio
async def test_auth_rate_limit_security_headers_and_cors(app, client) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"rate_limit_enabled": True, "auth_rate_limit_per_minute": 1}
    )
    login_payload = {"email": "missing@example.com", "password": "not-a-valid-password"}
    first = await client.post("/api/auth/login", json=login_payload)
    limited = await client.post("/api/auth/login", json=login_payload)
    register_payload = {
        "name": "Rate Limited Student",
        "email": f"{uuid4().hex}@example.com",
        "password": "Phase6-Register-Password!",
    }
    registered = await client.post("/api/auth/register", json=register_payload)
    register_limited = await client.post("/api/auth/register", json=register_payload)
    forgot_payload = {"email": "missing@example.com"}
    forgot = await client.post("/api/auth/forgot-password", json=forgot_payload)
    forgot_limited = await client.post("/api/auth/forgot-password", json=forgot_payload)

    assert first.status_code == 401
    assert registered.status_code == 201, registered.text
    assert forgot.status_code == 200, forgot.text
    assert limited.status_code == 429
    for response in (limited, register_limited, forgot_limited):
        assert int(response.headers["retry-after"]) > 0
        assert response.json()["error"]["code"] == "rate_limit_exceeded"
    for response in (first, limited, registered, forgot):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert response.headers["permissions-policy"]
        assert response.headers["cache-control"] == "no-store"


def test_cors_configuration_rejects_wildcard_with_credentials() -> None:
    base_settings = {
        "_env_file": None,
        "database_url": "postgresql+asyncpg://test:test@localhost/test",
        "jwt_secret_key": SecretStr("pytest-jwt-secret-that-is-long-enough-for-tests"),
    }
    for invalid_origin in ("*", "https://*", "http://localhost:invalid"):
        with pytest.raises(ValidationError):
            Settings(**base_settings, cors_origins=[invalid_origin])


@pytest.mark.asyncio
async def test_demo_seed_is_idempotent_and_populates_analytics(
    app,
    client,
    db_session,
) -> None:
    first = await seed_demo_data(db_session, DEMO_PASSWORD)
    second = await seed_demo_data(db_session, DEMO_PASSWORD)

    assert first.categories_created == 3
    assert first.students_created == 3
    assert first.quizzes_created == 4
    assert first.questions_created == 11
    assert first.attempts_created == 9
    assert second == type(second)(0, 0, 0, 0, 0)

    attempt_count = await db_session.scalar(select(func.count(Attempt.id)))
    assert attempt_count == 9
    student_token_response = await client.post(
        "/api/auth/login",
        json={
            "email": "student1@demo-quiz.example.com",
            "password": DEMO_PASSWORD,
        },
    )
    assert student_token_response.status_code == 200, student_token_response.text
    student_headers = {"Authorization": f"Bearer {student_token_response.json()['access_token']}"}
    leaderboard = await client.get("/api/leaderboard?scope=OVERALL", headers=student_headers)
    assert leaderboard.status_code == 200, leaderboard.text
    assert leaderboard.json()["entries"]
    weekly = await client.get("/api/leaderboard?scope=WEEKLY", headers=student_headers)
    monthly = await client.get("/api/leaderboard?scope=MONTHLY", headers=student_headers)
    category_id = await db_session.scalar(select(Category.id).where(Category.name == "Python"))
    category_board = await client.get(
        f"/api/leaderboard?scope=CATEGORY&category_id={category_id}",
        headers=student_headers,
    )
    assert weekly.status_code == 200 and weekly.json()["entries"]
    assert monthly.status_code == 200 and monthly.json()["entries"]
    assert category_board.status_code == 200 and category_board.json()["entries"]
    student_dashboard = await client.get("/api/student/dashboard", headers=student_headers)
    assert student_dashboard.status_code == 200
    assert student_dashboard.json()["total_finalized_attempts"] == 3

    _, admin_headers = await create_admin(db_session, app)
    dashboard = await client.get("/api/admin/dashboard", headers=admin_headers)
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["total_students"] == 3
    assert dashboard.json()["total_attempts"] == 9
    assert dashboard.json()["published_quizzes"] == 3
