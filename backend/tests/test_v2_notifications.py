import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_password
from app.models.attempt import Attempt
from app.models.category import Category
from app.models.enums import (
    AttemptStatus,
    Difficulty,
    NotificationEventType,
    NotificationStatus,
    QuizStatus,
    UserRole,
    UserStatus,
)
from app.models.notification import NotificationLog
from app.models.quiz import Quiz, QuizVersion
from app.models.user import User
from app.services import email_service
from app.services.email_service import ConsoleEmailSender, SmtpEmailSender, dispatch_notification


@pytest.mark.asyncio
async def test_console_email_sender_logs_metadata_without_message_body(caplog) -> None:
    caplog.set_level("INFO", logger="app.services.email_service")
    await ConsoleEmailSender().send("person@example.com", "Notice", "private body")

    record = next(record for record in caplog.records if record.message == "email_notification")
    assert record.recipient_email == "person@example.com"
    assert record.subject == "Notice"
    assert "private body" not in record.message


@pytest.mark.asyncio
async def test_smtp_sender_uses_asyncio_thread(monkeypatch) -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://test:test@localhost/test",
        jwt_secret_key="pytest-jwt-secret-that-is-long-enough-for-tests",
        email_backend="smtp",
        smtp_host="smtp.example.com",
    )
    called = {}

    async def fake_to_thread(function, *args):
        called["function"] = function
        called["args"] = args
        return None

    monkeypatch.setattr(email_service.asyncio, "to_thread", fake_to_thread)
    await SmtpEmailSender(settings).send("person@example.com", "Subject", "Body")

    assert called["function"].__name__ == "_send_sync"


@pytest.mark.asyncio
async def test_attempt_notification_is_idempotent(
    db_session: AsyncSession,
    app,
    monkeypatch,
) -> None:
    user = User(
        name="Notification User",
        email=f"{uuid4().hex}@example.com",
        password_hash=await asyncio.to_thread(hash_password, "unused-test-password"),
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    db_session.add(user)
    await db_session.commit()

    sends = 0

    class Sender:
        async def send(self, recipient: str, subject: str, body: str) -> None:
            nonlocal sends
            sends += 1

    monkeypatch.setattr(email_service, "get_email_sender", lambda _: Sender())
    category = Category(name=f"Notification {uuid4().hex[:8]}")
    db_session.add(category)
    await db_session.flush()
    quiz = Quiz(
        title="Notification Quiz",
        category_id=category.id,
        difficulty=Difficulty.EASY,
        duration_minutes=10,
        passing_percentage=70,
        negative_mark_penalty=0,
        max_attempts=1,
        status=QuizStatus.PUBLISHED,
    )
    db_session.add(quiz)
    await db_session.flush()
    version = QuizVersion(
        quiz_id=quiz.id,
        version_number=1,
        title=quiz.title,
        category_id=category.id,
        category_name=category.name,
        difficulty=quiz.difficulty,
        duration_minutes=quiz.duration_minutes,
        passing_percentage=quiz.passing_percentage,
        negative_mark_penalty=quiz.negative_mark_penalty,
        max_attempts=quiz.max_attempts,
        questions_snapshot={"questions": []},
    )
    db_session.add(version)
    await db_session.flush()
    quiz.current_version_id = version.id
    now = datetime.now(UTC)
    attempt = Attempt(
        quiz_id=quiz.id,
        quiz_version_id=version.id,
        user_id=user.id,
        status=AttemptStatus.COMPLETED,
        question_order=[],
        option_orders={},
        score=0,
        total_marks=1,
        percentage=0,
        correct_count=0,
        incorrect_count=0,
        unanswered_count=0,
        started_at=now - timedelta(minutes=1),
        expires_at=now + timedelta(minutes=9),
        completed_at=now,
        finalized_at=now,
    )
    db_session.add(attempt)
    await db_session.commit()
    attempt_id = attempt.id
    for _ in range(2):
        await dispatch_notification(
            db_session,
            app.state.settings,
            user,
            NotificationEventType.QUIZ_COMPLETED,
            "Quiz result",
            "Result details",
            attempt_id=attempt_id,
        )

    assert sends == 1
    log_count = await db_session.scalar(
        select(func.count(NotificationLog.id)).where(
            NotificationLog.attempt_id == attempt_id,
            NotificationLog.event_type == NotificationEventType.QUIZ_COMPLETED,
        )
    )
    assert log_count == 1


@pytest.mark.asyncio
async def test_sender_failure_is_recorded_without_raising(
    db_session: AsyncSession,
    app,
    monkeypatch,
) -> None:
    user = User(
        name="Notification Failure",
        email=f"{uuid4().hex}@example.com",
        password_hash="unused",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    db_session.add(user)
    await db_session.commit()

    class FailingSender:
        async def send(self, recipient: str, subject: str, body: str) -> None:
            raise RuntimeError("SMTP unavailable")

    monkeypatch.setattr(email_service, "get_email_sender", lambda _: FailingSender())
    await dispatch_notification(
        db_session,
        app.state.settings,
        user,
        NotificationEventType.PASSWORD_RESET,
        "Reset password",
        "Reset link",
    )

    log = await db_session.scalar(
        select(NotificationLog).where(NotificationLog.user_id == user.id)
    )
    assert log is not None
    assert log.status == NotificationStatus.FAILED
    assert log.error_message == "RuntimeError"


@pytest.mark.asyncio
async def test_password_reset_sender_failure_does_not_fail_http(
    client,
    db_session,
    app,
    monkeypatch,
) -> None:
    user = User(
        name="Password Reset Failure",
        email=f"{uuid4().hex}@example.com",
        password_hash="unused",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    db_session.add(user)
    await db_session.commit()

    class FailingSender:
        async def send(self, recipient: str, subject: str, body: str) -> None:
            raise RuntimeError("SMTP unavailable")

    monkeypatch.setattr(email_service, "get_email_sender", lambda _: FailingSender())
    response = await client.post("/api/auth/forgot-password", json={"email": user.email})

    assert response.status_code == 200
    assert response.json()["message"].startswith("If the account exists")
