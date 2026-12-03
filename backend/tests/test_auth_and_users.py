import asyncio
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

import pytest
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, hash_reset_token
from app.models.attempt import Attempt
from app.models.category import Category
from app.models.enums import AttemptStatus, Difficulty, QuizStatus, UserRole, UserStatus
from app.models.quiz import Quiz, QuizVersion
from app.models.user import PasswordResetToken, User

PASSWORD = "Secur3-Test-Password!"
ADMIN_PASSWORD = "Secur3-Admin-Password!"


async def register_student(client, *, name: str = "Test Student", email: str | None = None):
    return await client.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email or f"{uuid4().hex}@example.com",
            "password": PASSWORD,
        },
    )


async def create_admin(session: AsyncSession) -> User:
    admin = User(
        name="Platform Admin",
        email="admin@example.com",
        password_hash=await run_in_threadpool(hash_password, ADMIN_PASSWORD),
        role=UserRole.ADMIN,
        status=UserStatus.ACTIVE,
    )
    session.add(admin)
    await session.commit()
    return admin


async def login(client, email: str, password: str = PASSWORD) -> str:
    response = await client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def reset_token_from_logs(client, caplog, email: str) -> str:
    caplog.clear()
    caplog.set_level("INFO", logger="app.services.auth_service")
    response = await client.post("/api/auth/forgot-password", json={"email": email})
    assert response.status_code == 200
    records = [
        record
        for record in caplog.records
        if record.name == "app.services.auth_service" and getattr(record, "email", None) == email
    ]
    assert records
    link = records[-1].reset_link
    token = parse_qs(urlparse(link).query)["token"][0]
    assert re.fullmatch(r"[A-Za-z0-9_-]{40,}", token)
    return token


async def seed_quiz_attempt(
    session: AsyncSession,
    user_id,
    *,
    percentage: str,
    score: int,
    version: QuizVersion | None = None,
) -> QuizVersion:
    if version is None:
        category = Category(name=f"Category {uuid4().hex[:8]}")
        session.add(category)
        await session.flush()
        quiz = Quiz(
            title="Versioned Quiz",
            category_id=category.id,
            difficulty=Difficulty.MEDIUM,
            duration_minutes=20,
            passing_percentage=70,
            max_attempts=2,
            status=QuizStatus.DRAFT,
        )
        session.add(quiz)
        await session.flush()
        version = QuizVersion(
            quiz_id=quiz.id,
            version_number=1,
            title=quiz.title,
            category_id=category.id,
            category_name=category.name,
            difficulty=quiz.difficulty,
            duration_minutes=quiz.duration_minutes,
            passing_percentage=quiz.passing_percentage,
            max_attempts=quiz.max_attempts,
            questions_snapshot={"questions": []},
        )
        session.add(version)
        await session.flush()
        quiz.current_version_id = version.id
    started_at = datetime.now(UTC) - timedelta(minutes=5)
    session.add(
        Attempt(
            quiz_id=version.quiz_id,
            quiz_version_id=version.id,
            user_id=user_id,
            status=AttemptStatus.COMPLETED,
            question_order=[],
            option_orders={},
            score=score,
            total_marks=100,
            percentage=percentage,
            correct_count=1,
            incorrect_count=0,
            unanswered_count=0,
            started_at=started_at,
            expires_at=started_at + timedelta(minutes=20),
            completed_at=started_at + timedelta(minutes=2),
            finalized_at=started_at + timedelta(minutes=2),
        )
    )
    await session.commit()
    return version


@pytest.mark.asyncio
async def test_register_normalizes_email_and_rejects_case_insensitive_duplicate(client) -> None:
    response = await register_student(client, email="  Student@Example.Com  ")
    assert response.status_code == 201, response.text
    assert response.json()["email"] == "student@example.com"
    assert response.json()["role"] == "STUDENT"
    assert response.json()["status"] == "ACTIVE"
    assert "password_hash" not in response.json()

    duplicate = await register_student(client, email="STUDENT@example.com")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


@pytest.mark.asyncio
async def test_registration_rejects_weak_password(client) -> None:
    response = await client.post(
        "/api/auth/register",
        json={
            "name": "Weak Password",
            "email": "weak-password@example.com",
            "password": "short",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.asyncio
async def test_concurrent_duplicate_registration_preserves_unique_email_invariant(client) -> None:
    email = "concurrent-registration@example.com"
    responses = await asyncio.gather(
        register_student(client, email=email),
        register_student(client, email=email.upper()),
    )
    assert sorted(response.status_code for response in responses) == [201, 409]


@pytest.mark.asyncio
async def test_login_me_and_inactive_login(client, db_session) -> None:
    registered = await register_student(client, email="inactive@example.com")
    user_id = registered.json()["id"]
    token = await login(client, "inactive@example.com")
    me = await client.get("/api/auth/me", headers=bearer(token))
    assert me.status_code == 200
    assert me.json()["id"] == user_id

    user = await db_session.get(User, user_id)
    user.status = UserStatus.INACTIVE
    user.token_version += 1
    await db_session.commit()

    response = await client.post(
        "/api/auth/login",
        json={"email": "inactive@example.com", "password": PASSWORD},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_unknown_email_login_uses_same_unauthorized_response(client) -> None:
    missing = await client.post(
        "/api/auth/login",
        json={"email": "missing@example.com", "password": PASSWORD},
    )
    invalid = await register_student(client, email="wrong-password@example.com")
    assert invalid.status_code == 201
    wrong_password = await client.post(
        "/api/auth/login",
        json={"email": "wrong-password@example.com", "password": "Other-Password-123!"},
    )
    assert missing.status_code == wrong_password.status_code == 401
    assert missing.json() == wrong_password.json()


@pytest.mark.asyncio
async def test_logout_revokes_existing_access_token(client) -> None:
    await register_student(client, email="logout@example.com")
    token = await login(client, "logout@example.com")
    logout_response = await client.post("/api/auth/logout", headers=bearer(token))
    assert logout_response.status_code == 204
    me = await client.get("/api/auth/me", headers=bearer(token))
    assert me.status_code == 401


@pytest.mark.asyncio
async def test_forgot_password_response_is_uniform_and_reset_is_single_use(
    client,
    caplog,
    db_session,
) -> None:
    await register_student(client, email="reset@example.com")
    existing = await client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    missing = await client.post(
        "/api/auth/forgot-password",
        json={"email": "not-found@example.com"},
    )
    assert existing.status_code == missing.status_code == 200
    assert existing.json() == missing.json()

    old_access_token = await login(client, "reset@example.com")
    older_token = await reset_token_from_logs(client, caplog, "reset@example.com")
    token = await reset_token_from_logs(client, caplog, "reset@example.com")
    stored_token = await db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_reset_token(token))
    )
    assert stored_token is not None
    assert stored_token.token_hash != token
    assert older_token != token
    reset = await client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "N3w-Secure-Password!"},
    )
    assert reset.status_code == 200
    assert (await client.get("/api/auth/me", headers=bearer(old_access_token))).status_code == 401

    reused = await client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "An0ther-Secure-Password!"},
    )
    assert reused.status_code == 400
    older_reset = await client.post(
        "/api/auth/reset-password",
        json={"token": older_token, "new_password": "An0ther-Secure-Password!"},
    )
    assert older_reset.status_code == 400
    assert (
        await client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "N3w-Secure-Password!"},
        )
    ).status_code == 200


@pytest.mark.asyncio
async def test_expired_password_reset_token_is_rejected(client, db_session) -> None:
    registered = await register_student(client, email="expired-reset@example.com")
    raw_token = "A" * 43
    db_session.add(
        PasswordResetToken(
            user_id=registered.json()["id"],
            token_hash=hash_reset_token(raw_token),
            expires_at=datetime.now(UTC) - timedelta(seconds=1),
        )
    )
    await db_session.commit()

    response = await client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "N3w-Secure-Password!"},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_admin_routes_enforce_role_and_report_search_kpis_and_history(
    client,
    db_session,
) -> None:
    admin = await create_admin(db_session)
    student_response = await register_student(
        client,
        name="Analytics Student",
        email="analytics@example.com",
    )
    student_id = student_response.json()["id"]
    version = await seed_quiz_attempt(db_session, UUID(student_id), percentage="80.00", score=80)
    await seed_quiz_attempt(
        db_session,
        UUID(student_id),
        percentage="100.00",
        score=100,
        version=version,
    )

    student_token = await login(client, "analytics@example.com")
    forbidden = await client.get("/api/users", headers=bearer(student_token))
    assert forbidden.status_code == 403

    admin_login_response = await client.post(
        "/api/auth/login",
        json={"email": admin.email, "password": ADMIN_PASSWORD},
    )
    assert admin_login_response.status_code == 200
    admin_token = admin_login_response.json()["access_token"]
    listing = await client.get(
        "/api/users",
        params={"search": "ANALYTICS", "limit": 1},
        headers=bearer(admin_token),
    )
    assert listing.status_code == 200, listing.text
    data = listing.json()
    assert data["total"] == 1
    assert data["items"][0]["quizzes_attempted"] == 1
    assert data["items"][0]["average_score"] == "90.00"
    assert data["items"][0]["highest_score"] == "100.00"

    detail = await client.get(f"/api/users/{student_id}", headers=bearer(admin_token))
    assert detail.status_code == 200
    assert len(detail.json()["attempts"]) == 2
    assert {attempt["quiz_title"] for attempt in detail.json()["attempts"]} == {"Versioned Quiz"}


@pytest.mark.asyncio
async def test_admin_deactivation_revokes_student_token_and_reactivation_requires_login(
    client,
    db_session,
) -> None:
    admin = await create_admin(db_session)
    student = await register_student(client, email="deactivate@example.com")
    student_id = student.json()["id"]
    student_token = await login(client, "deactivate@example.com")
    admin_token = await login(client, admin.email, ADMIN_PASSWORD)

    deactivated = await client.patch(
        f"/api/users/{student_id}/status",
        json={"status": "INACTIVE"},
        headers=bearer(admin_token),
    )
    assert deactivated.status_code == 204
    assert (await client.get("/api/auth/me", headers=bearer(student_token))).status_code == 401
    assert (
        await client.post(
            "/api/auth/login",
            json={"email": "deactivate@example.com", "password": PASSWORD},
        )
    ).status_code == 403

    activated = await client.patch(
        f"/api/users/{student_id}/status",
        json={"status": "ACTIVE"},
        headers=bearer(admin_token),
    )
    assert activated.status_code == 204
    fresh_token = await login(client, "deactivate@example.com")
    assert (await client.get("/api/auth/me", headers=bearer(fresh_token))).status_code == 200


@pytest.mark.asyncio
async def test_admin_cannot_deactivate_or_delete_self(client, db_session) -> None:
    admin = await create_admin(db_session)
    admin_token = await login(client, admin.email, ADMIN_PASSWORD)

    deactivation = await client.patch(
        f"/api/users/{admin.id}/status",
        json={"status": "INACTIVE"},
        headers=bearer(admin_token),
    )
    deletion = await client.delete(f"/api/users/{admin.id}", headers=bearer(admin_token))
    assert deactivation.status_code == deletion.status_code == 409


@pytest.mark.asyncio
async def test_student_with_attempts_cannot_be_deleted(client, db_session) -> None:
    admin = await create_admin(db_session)
    student_response = await register_student(client, email="attempt-owner@example.com")
    student_id = student_response.json()["id"]
    await seed_quiz_attempt(db_session, UUID(student_id), percentage="80.00", score=80)
    admin_token = await login(client, admin.email, ADMIN_PASSWORD)

    deletion = await client.delete(
        f"/api/users/{student_id}",
        headers=bearer(admin_token),
    )
    assert deletion.status_code == 409
    assert await db_session.scalar(select(User.id).where(User.id == student_id)) is not None


@pytest.mark.asyncio
async def test_admin_can_delete_student_without_attempt_history(client, db_session) -> None:
    admin = await create_admin(db_session)
    student_response = await register_student(client, email="delete-me@example.com")
    student_id = student_response.json()["id"]
    admin_token = await login(client, admin.email, ADMIN_PASSWORD)

    deletion = await client.delete(
        f"/api/users/{student_id}",
        headers=bearer(admin_token),
    )
    assert deletion.status_code == 204
    assert await db_session.scalar(select(User.id).where(User.id == student_id)) is None


@pytest.mark.asyncio
async def test_access_token_expiration_is_enforced(client, db_session, app) -> None:
    registered = await register_student(client, email="expired-jwt@example.com")
    user_id = registered.json()["id"]
    user = await db_session.get(User, user_id)
    from app.core.security import create_access_token

    expired, _ = create_access_token(
        app.state.settings,
        user.id,
        user.role,
        user.token_version,
        now=datetime.now(UTC) - timedelta(hours=1),
    )
    response = await client.get("/api/auth/me", headers=bearer(expired))
    assert response.status_code == 401
