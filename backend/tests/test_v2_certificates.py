from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import create_access_token
from app.models.attempt import Attempt
from app.models.category import Category
from app.models.certificate import Certificate
from app.models.enums import AttemptStatus, Difficulty, QuizStatus, UserRole, UserStatus
from app.models.quiz import Quiz, QuizVersion
from app.models.user import User
from app.services.certificate_service import issue_certificate_if_passed
from app.services.pdf_service import render_certificate_pdf


async def _create_certificate_context(
    session: AsyncSession,
    app,
    *,
    percentage: Decimal = Decimal("85.00"),
    status: AttemptStatus = AttemptStatus.COMPLETED,
) -> tuple[User, dict[str, str], Attempt, QuizVersion]:
    user = User(
        name="Certificate Recipient",
        email=f"{uuid4().hex}@example.com",
        password_hash="unused",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    category = Category(name=f"Certificates {uuid4().hex[:8]}")
    session.add_all([user, category])
    await session.flush()

    quiz_id = uuid4()
    version_id = uuid4()
    quiz = Quiz(
        id=quiz_id,
        title="Certificate Quiz",
        category_id=category.id,
        difficulty=Difficulty.EASY,
        duration_minutes=10,
        passing_percentage=70,
        max_attempts=1,
        status=QuizStatus.PUBLISHED,
    )
    session.add(quiz)
    await session.flush()
    version = QuizVersion(
        id=version_id,
        quiz_id=quiz.id,
        version_number=1,
        title=quiz.title,
        category_id=category.id,
        category_name=category.name,
        difficulty=quiz.difficulty,
        duration_minutes=quiz.duration_minutes,
        passing_percentage=quiz.passing_percentage,
        negative_mark_penalty=Decimal("0.00"),
        max_attempts=quiz.max_attempts,
        questions_snapshot={"questions": []},
    )
    session.add(version)
    await session.flush()
    quiz.current_version_id = version.id

    now = datetime.now(UTC)
    attempt = Attempt(
        quiz_id=quiz.id,
        quiz_version_id=version.id,
        user_id=user.id,
        status=status,
        question_order=[],
        option_orders={},
        score=Decimal("85.00"),
        total_marks=100,
        percentage=percentage,
        correct_count=1,
        incorrect_count=0,
        unanswered_count=0,
        started_at=now - timedelta(minutes=5),
        expires_at=now + timedelta(minutes=5),
        completed_at=now,
        finalized_at=now,
    )
    session.add(attempt)
    await session.commit()

    token, _ = create_access_token(app.state.settings, user.id, user.role, user.token_version)
    return user, {"Authorization": f"Bearer {token}"}, attempt, version


async def _issue(
    session: AsyncSession,
    user: User,
    attempt: Attempt,
    version: QuizVersion,
) -> Certificate | None:
    return await issue_certificate_if_passed(
        session,
        attempt,
        user,
        version,
        datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_certificate_issuance_is_pass_only_and_idempotent(db_session, app) -> None:
    user, _, attempt, version = await _create_certificate_context(db_session, app)
    first = await _issue(db_session, user, attempt, version)
    second = await _issue(db_session, user, attempt, version)
    assert first is not None
    assert second is not None
    assert first.id == second.id
    assert len(first.verification_code) >= 20

    failing_user, _, failing_attempt, failing_version = await _create_certificate_context(
        db_session,
        app,
        percentage=Decimal("20.00"),
    )
    assert await _issue(db_session, failing_user, failing_attempt, failing_version) is None

    active_user, _, active_attempt, active_version = await _create_certificate_context(
        db_session,
        app,
        status=AttemptStatus.IN_PROGRESS,
    )
    assert await _issue(db_session, active_user, active_attempt, active_version) is None


@pytest.mark.asyncio
async def test_owner_admin_download_verify_and_revoke_certificate(client, db_session, app) -> None:
    student, student_headers, attempt, version = await _create_certificate_context(
        db_session,
        app,
    )
    certificate = await _issue(db_session, student, attempt, version)
    assert certificate is not None
    await db_session.commit()

    other, other_headers, _, _ = await _create_certificate_context(db_session, app)
    owner_download = await client.get(
        f"/api/attempts/{attempt.id}/certificate",
        headers=student_headers,
    )
    assert owner_download.status_code == 200
    assert owner_download.headers["content-type"] == "application/pdf"
    assert owner_download.content.startswith(b"%PDF-")

    forbidden_download = await client.get(
        f"/api/attempts/{attempt.id}/certificate",
        headers=other_headers,
    )
    assert forbidden_download.status_code == 404

    verify = await client.get(
        f"/api/certificates/verify/{certificate.verification_code}",
    )
    assert verify.status_code == 200
    public = verify.json()
    assert public["status"] == "VALID"
    assert public["recipient_name"] == student.name
    assert not {"email", "user_id", "attempt_id"} & public.keys()

    admin = User(
        name="Certificate Admin",
        email=f"{uuid4().hex}@example.com",
        password_hash="unused",
        role=UserRole.ADMIN,
        status=UserStatus.ACTIVE,
    )
    db_session.add(admin)
    await db_session.commit()
    admin_token, _ = create_access_token(
        app.state.settings,
        admin.id,
        admin.role,
        admin.token_version,
    )
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    admin_download = await client.get(
        f"/api/attempts/{attempt.id}/certificate",
        headers=admin_headers,
    )
    assert admin_download.status_code == 200
    revoked = await client.patch(
        f"/api/admin/certificates/{certificate.id}/revoke",
        headers=admin_headers,
        json={"reason": "Issued in error"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "REVOKED"

    verify_after_revoke = await client.get(
        f"/api/certificates/verify/{certificate.verification_code}",
    )
    assert verify_after_revoke.json()["status"] == "REVOKED"
    revoked_download = await client.get(
        f"/api/attempts/{attempt.id}/certificate",
        headers=student_headers,
    )
    assert revoked_download.status_code == 409
    assert other.id != student.id


@pytest.mark.asyncio
async def test_public_certificate_verification_is_rate_limited(client, db_session, app) -> None:
    student, _, attempt, version = await _create_certificate_context(db_session, app)
    certificate = await _issue(db_session, student, attempt, version)
    assert certificate is not None
    await db_session.commit()
    app.state.settings = app.state.settings.model_copy(
        update={"rate_limit_enabled": True, "auth_rate_limit_per_minute": 1}
    )
    app.state.auth_rate_limiter = SlidingWindowRateLimiter()

    url = f"/api/certificates/verify/{certificate.verification_code}"
    assert (await client.get(url)).status_code == 200
    limited = await client.get(url)
    assert limited.status_code == 429


def test_certificate_pdf_is_rendered_in_memory() -> None:
    certificate = Certificate(
        attempt_id=uuid4(),
        verification_code="certificate-code-123456",
        recipient_name="A Recipient",
        quiz_title="A Quiz",
        percentage_snapshot=Decimal("90.00"),
        issued_at=datetime.now(UTC),
    )

    output = render_certificate_pdf(certificate)

    assert output.startswith(b"%PDF-")
    assert len(output) > 1000
