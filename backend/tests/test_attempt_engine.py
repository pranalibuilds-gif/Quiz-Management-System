import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

import app.main as main_module
from app.core.security import create_access_token
from app.models.attempt import Attempt, AttemptAnswer
from app.models.category import Category
from app.models.enums import AttemptStatus, Difficulty, QuizStatus, UserRole, UserStatus
from app.models.quiz import Quiz, QuizVersion
from app.models.user import User
from app.services import attempt_service
from app.services.attempt_service import sweep_expired_attempts


async def create_user(
    session: AsyncSession,
    app,
    *,
    role: UserRole = UserRole.STUDENT,
) -> tuple[User, dict[str, str]]:
    user = User(
        name=f"{role.value.title()} {uuid4().hex[:6]}",
        email=f"{uuid4().hex}@example.com",
        password_hash="unused-test-password-hash",
        role=role,
        status=UserStatus.ACTIVE,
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


async def create_published_quiz(
    session: AsyncSession,
    *,
    max_attempts: int = 2,
    duration_minutes: int = 20,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
) -> tuple[Quiz, QuizVersion, dict[UUID, dict[str, UUID]]]:
    category = Category(name=f"Category {uuid4().hex[:8]}")
    session.add(category)
    await session.flush()

    quiz = Quiz(
        title=f"Attempt Quiz {uuid4().hex[:8]}",
        description="A frozen assessment snapshot.",
        category_id=category.id,
        difficulty=Difficulty.MEDIUM,
        duration_minutes=duration_minutes,
        passing_percentage=70,
        max_attempts=max_attempts,
        status=QuizStatus.DRAFT,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    session.add(quiz)
    await session.flush()

    questions = []
    correct_options: dict[UUID, dict[str, UUID]] = {}
    for index, marks in enumerate((5, 5), start=1):
        question_id = uuid4()
        correct_option_id = uuid4()
        wrong_option_id = uuid4()
        questions.append(
            {
                "id": str(question_id),
                "question_text": f"Question {index}",
                "marks": marks,
                "explanation": f"Explanation {index}",
                "difficulty": Difficulty.MEDIUM.value,
                "order_index": index,
                "options": [
                    {
                        "id": str(correct_option_id),
                        "option_text": f"Correct {index}",
                        "is_correct": True,
                        "order_index": 1,
                    },
                    {
                        "id": str(wrong_option_id),
                        "option_text": f"Incorrect {index}",
                        "is_correct": False,
                        "order_index": 2,
                    },
                ],
            }
        )
        correct_options[question_id] = {
            "correct": correct_option_id,
            "wrong": wrong_option_id,
        }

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
        questions_snapshot={"questions": questions},
    )
    session.add(version)
    await session.flush()
    quiz.current_version_id = version.id
    quiz.status = QuizStatus.PUBLISHED
    await session.commit()
    return quiz, version, correct_options


async def update_attempt_times(
    session: AsyncSession,
    attempt_id: UUID,
    *,
    expires_at: datetime,
    answer_time: datetime | None = None,
) -> None:
    values = {"expires_at": expires_at, "started_at": expires_at - timedelta(minutes=20)}
    await session.execute(update(Attempt).where(Attempt.id == attempt_id).values(**values))
    if answer_time is not None:
        await session.execute(
            update(AttemptAnswer)
            .where(AttemptAnswer.attempt_id == attempt_id)
            .values(answered_at=answer_time)
        )
    await session.commit()


async def test_resume_randomization_answer_upsert_clear_and_snapshot_grading(
    app,
    client,
    db_session,
    monkeypatch,
) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"submit_grace_seconds": 60, "enable_sweeper": False}
    )
    student, headers = await create_user(db_session, app)
    quiz, version, correct_options = await create_published_quiz(db_session)

    class ReverseRandom:
        @staticmethod
        def shuffle(values: list[str]) -> None:
            values.reverse()

    monkeypatch.setattr(attempt_service.random, "SystemRandom", lambda: ReverseRandom())
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert started.status_code == 200, started.text
    active = started.json()
    assert active["status"] == "IN_PROGRESS"
    assert "is_correct" not in started.text
    assert "explanation" not in started.text
    snapshot_questions = version.questions_snapshot["questions"]
    assert [question["id"] for question in active["questions"]] == [
        question["id"] for question in reversed(snapshot_questions)
    ]
    for question in active["questions"]:
        snapshot_question = next(
            item for item in snapshot_questions if item["id"] == question["id"]
        )
        assert [option["id"] for option in question["options"]] == [
            option["id"] for option in reversed(snapshot_question["options"])
        ]
    active_review = await client.get(
        f"/api/attempts/{active['attempt_id']}",
        headers=headers,
    )
    assert active_review.status_code == 409

    refreshed = await client.get(
        f"/api/attempts/{active['attempt_id']}/active",
        headers=headers,
    )
    resumed = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert refreshed.status_code == 200, refreshed.text
    assert resumed.status_code == 200, resumed.text
    assert active["questions"] == refreshed.json()["questions"] == resumed.json()["questions"]

    first_question_id = UUID(active["questions"][0]["id"])
    second_question_id = UUID(active["questions"][1]["id"])
    for question_id, selected_option_id in (
        (first_question_id, correct_options[first_question_id]["wrong"]),
        (first_question_id, correct_options[first_question_id]["correct"]),
        (second_question_id, correct_options[second_question_id]["wrong"]),
    ):
        saved = await client.put(
            f"/api/attempts/{active['attempt_id']}/answers",
            headers=headers,
            json={
                "question_id": str(question_id),
                "selected_option_id": str(selected_option_id),
            },
        )
        assert saved.status_code == 204, saved.text

    cleared = await client.put(
        f"/api/attempts/{active['attempt_id']}/answers",
        headers=headers,
        json={"question_id": str(second_question_id), "selected_option_id": None},
    )
    assert cleared.status_code == 204, cleared.text

    refreshed_after_save = await client.get(
        f"/api/attempts/{active['attempt_id']}/active",
        headers=headers,
    )
    assert refreshed_after_save.status_code == 200
    assert {
        question["id"]: question["selected_option_id"]
        for question in refreshed_after_save.json()["questions"]
    } == {
        str(first_question_id): str(correct_options[first_question_id]["correct"]),
        str(second_question_id): None,
    }

    submitted = await client.post(
        f"/api/attempts/{active['attempt_id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    result = submitted.json()
    assert result["status"] == "COMPLETED"
    assert result["score"] == 5
    assert result["total_marks"] == 10
    assert result["percentage"] == "50.00"
    assert result["passed"] is False
    assert result["correct_count"] == 1
    assert result["incorrect_count"] == 0
    assert result["unanswered_count"] == 1
    assert [question["id"] for question in result["questions"]] == [
        question["id"] for question in active["questions"]
    ]
    assert all(question["explanation"] for question in result["questions"])

    active_after_submit = await client.get(
        f"/api/attempts/{active['attempt_id']}/active",
        headers=headers,
    )
    assert active_after_submit.status_code == 409
    history = await client.get("/api/attempts", headers=headers)
    assert history.status_code == 200, history.text
    assert len(history.json()) == 1
    assert version.id == UUID(result["quiz_version_id"])
    persisted_attempt = await db_session.get(Attempt, UUID(active["attempt_id"]))
    assert persisted_attempt is not None
    assert student.id == persisted_attempt.user_id


async def test_grace_window_allows_resume_and_submit_but_rejects_answer_mutations(
    app,
    client,
    db_session,
) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"submit_grace_seconds": 60, "enable_sweeper": False}
    )
    _, headers = await create_user(db_session, app)
    quiz, _, _ = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert started.status_code == 200, started.text
    active = started.json()
    expires_at = datetime.now(UTC) - timedelta(seconds=5)
    await update_attempt_times(db_session, UUID(active["attempt_id"]), expires_at=expires_at)

    resumed = await client.get(
        f"/api/attempts/{active['attempt_id']}/active",
        headers=headers,
    )
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["remaining_seconds"] == 0
    assert resumed.json()["is_submittable"] is True
    start_resume = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert start_resume.status_code == 200, start_resume.text
    assert start_resume.json()["attempt_id"] == active["attempt_id"]

    answer = await client.put(
        f"/api/attempts/{active['attempt_id']}/answers",
        headers=headers,
        json={
            "question_id": active["questions"][0]["id"],
            "selected_option_id": active["questions"][0]["options"][0]["id"],
        },
    )
    assert answer.status_code == 409

    submitted = await client.post(
        f"/api/attempts/{active['attempt_id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "COMPLETED"
    assert datetime.fromisoformat(submitted.json()["completed_at"]) == expires_at


async def test_exact_expiration_and_grace_deadline_boundaries(
    app,
    client,
    db_session,
    monkeypatch,
) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"submit_grace_seconds": 60, "enable_sweeper": False}
    )
    _, headers = await create_user(db_session, app)
    quiz, _, _ = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert started.status_code == 200, started.text
    active = started.json()
    expires_at = datetime.now(UTC) + timedelta(minutes=5)
    await update_attempt_times(db_session, UUID(active["attempt_id"]), expires_at=expires_at)

    async def exact_expiration(_session: AsyncSession) -> datetime:
        return expires_at

    monkeypatch.setattr(attempt_service, "_database_now", exact_expiration)
    answer = await client.put(
        f"/api/attempts/{active['attempt_id']}/answers",
        headers=headers,
        json={
            "question_id": active["questions"][0]["id"],
            "selected_option_id": active["questions"][0]["options"][0]["id"],
        },
    )
    assert answer.status_code == 409
    attempt = await db_session.get(Attempt, UUID(active["attempt_id"]))
    assert attempt is not None
    assert attempt.status == AttemptStatus.IN_PROGRESS
    assert (
        await db_session.scalar(
            select(AttemptAnswer.id).where(AttemptAnswer.attempt_id == attempt.id)
        )
        is None
    )

    grace_deadline = expires_at + timedelta(seconds=app.state.settings.submit_grace_seconds)

    async def exact_grace_deadline(_session: AsyncSession) -> datetime:
        return grace_deadline

    monkeypatch.setattr(attempt_service, "_database_now", exact_grace_deadline)
    active_at_grace = await client.get(
        f"/api/attempts/{active['attempt_id']}/active",
        headers=headers,
    )
    assert active_at_grace.status_code == 200, active_at_grace.text
    assert active_at_grace.json()["remaining_seconds"] == 0
    assert active_at_grace.json()["is_submittable"] is True
    submitted = await client.post(
        f"/api/attempts/{active['attempt_id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "COMPLETED"
    assert datetime.fromisoformat(submitted.json()["finalized_at"]) == grace_deadline


async def test_lazy_expiration_grades_only_pre_deadline_answers_before_quota_check(
    app,
    client,
    db_session,
) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"submit_grace_seconds": 30, "enable_sweeper": False}
    )
    _, headers = await create_user(db_session, app)
    _, second_headers = await create_user(db_session, app)
    quiz, _, correct_options = await create_published_quiz(db_session, max_attempts=1)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert started.status_code == 200, started.text
    active = started.json()
    second_started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=second_headers)
    assert second_started.status_code == 200, second_started.text
    second_active = second_started.json()
    first_question_id = UUID(active["questions"][0]["id"])
    answer_time = datetime.now(UTC) - timedelta(minutes=5)
    saved = await client.put(
        f"/api/attempts/{active['attempt_id']}/answers",
        headers=headers,
        json={
            "question_id": str(first_question_id),
            "selected_option_id": str(correct_options[first_question_id]["correct"]),
        },
    )
    assert saved.status_code == 204, saved.text
    expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await update_attempt_times(
        db_session,
        UUID(active["attempt_id"]),
        expires_at=expires_at,
        answer_time=answer_time,
    )
    second_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await update_attempt_times(
        db_session,
        UUID(second_active["attempt_id"]),
        expires_at=second_expires_at,
    )

    stale_read = await client.get(
        f"/api/attempts/{active['attempt_id']}/active",
        headers=headers,
    )
    assert stale_read.status_code == 409
    attempt = await db_session.get(Attempt, UUID(active["attempt_id"]))
    assert attempt is not None
    assert attempt.status == AttemptStatus.EXPIRED

    second_start = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert second_start.status_code == 409
    second_stale_start = await client.post(
        f"/api/quizzes/{quiz.id}/start",
        headers=second_headers,
    )
    assert second_stale_start.status_code == 409
    second_attempt = await db_session.get(Attempt, UUID(second_active["attempt_id"]))
    assert second_attempt is not None
    assert second_attempt.status == AttemptStatus.EXPIRED
    result = await client.get(f"/api/attempts/{active['attempt_id']}", headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "EXPIRED"
    assert result.json()["score"] == 5
    assert result.json()["correct_count"] == 1


async def test_sweeper_expires_abandoned_attempt_and_grades_frozen_snapshot(
    app,
    client,
    db_session,
) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"submit_grace_seconds": 30, "enable_sweeper": False}
    )
    _, headers = await create_user(db_session, app)
    quiz, _, correct_options = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert started.status_code == 200, started.text
    active = started.json()
    question_id = UUID(active["questions"][0]["id"])
    saved = await client.put(
        f"/api/attempts/{active['attempt_id']}/answers",
        headers=headers,
        json={
            "question_id": str(question_id),
            "selected_option_id": str(correct_options[question_id]["correct"]),
        },
    )
    assert saved.status_code == 204, saved.text
    expires_at = datetime.now(UTC) - timedelta(minutes=2)
    await update_attempt_times(
        db_session,
        UUID(active["attempt_id"]),
        expires_at=expires_at,
        answer_time=expires_at - timedelta(seconds=1),
    )

    swept = await sweep_expired_attempts(app.state.session_factory, app.state.settings)
    assert swept == 1
    result = await client.get(f"/api/attempts/{active['attempt_id']}", headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "EXPIRED"
    assert result.json()["score"] == 5
    assert datetime.fromisoformat(result.json()["completed_at"]) == expires_at


async def test_submit_after_grace_finalizes_expired_and_is_idempotent(
    app,
    client,
    db_session,
) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"submit_grace_seconds": 30, "enable_sweeper": False}
    )
    _, headers = await create_user(db_session, app)
    quiz, _, _ = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=headers)
    assert started.status_code == 200, started.text
    active = started.json()
    expires_at = datetime.now(UTC) - timedelta(minutes=2)
    await update_attempt_times(db_session, UUID(active["attempt_id"]), expires_at=expires_at)

    submitted = await client.post(
        f"/api/attempts/{active['attempt_id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "EXPIRED"
    assert datetime.fromisoformat(submitted.json()["completed_at"]) == expires_at

    repeated = await client.post(
        f"/api/attempts/{active['attempt_id']}/submit",
        headers=headers,
    )
    assert repeated.status_code == 200, repeated.text
    assert repeated.json() == submitted.json()


async def test_unpublishing_blocks_new_starts_but_not_existing_attempt_submission(
    app,
    client,
    db_session,
) -> None:
    _, student_headers = await create_user(db_session, app)
    _, second_student_headers = await create_user(db_session, app)
    quiz, _, correct_options = await create_published_quiz(db_session)
    started = await client.post(f"/api/quizzes/{quiz.id}/start", headers=student_headers)
    assert started.status_code == 200, started.text
    active = started.json()
    question_id = UUID(active["questions"][0]["id"])
    await db_session.execute(
        update(Quiz).where(Quiz.id == quiz.id).values(status=QuizStatus.UNPUBLISHED)
    )
    await db_session.commit()

    new_start = await client.post(
        f"/api/quizzes/{quiz.id}/start",
        headers=second_student_headers,
    )
    assert new_start.status_code == 404
    resumed = await client.post(f"/api/quizzes/{quiz.id}/start", headers=student_headers)
    assert resumed.status_code == 200
    assert resumed.json()["attempt_id"] == active["attempt_id"]

    saved = await client.put(
        f"/api/attempts/{active['attempt_id']}/answers",
        headers=student_headers,
        json={
            "question_id": str(question_id),
            "selected_option_id": str(correct_options[question_id]["correct"]),
        },
    )
    assert saved.status_code == 204, saved.text
    submitted = await client.post(
        f"/api/attempts/{active['attempt_id']}/submit",
        headers=student_headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["quiz_version_id"] == str(active["quiz_version_id"])
    assert submitted.json()["score"] == 5


async def test_attempt_start_obeys_utc_quiz_schedule(app, client, db_session) -> None:
    _, headers = await create_user(db_session, app)
    future_quiz, _, _ = await create_published_quiz(
        db_session,
        starts_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    ended_quiz, _, _ = await create_published_quiz(
        db_session,
        ends_at=datetime.now(UTC) - timedelta(minutes=5),
    )

    future_start = await client.post(
        f"/api/quizzes/{future_quiz.id}/start",
        headers=headers,
    )
    ended_start = await client.post(
        f"/api/quizzes/{ended_quiz.id}/start",
        headers=headers,
    )
    assert future_start.status_code == 404
    assert ended_start.status_code == 404


async def test_application_lifespan_starts_and_stops_enabled_sweeper(app, monkeypatch) -> None:
    settings = app.state.settings.model_copy(update={"enable_sweeper": True})
    lifespan_app = main_module.create_app(settings)
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def wait_for_cancellation(_session_factory, _settings) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(main_module, "run_attempt_sweeper", wait_for_cancellation)
    async with lifespan_app.router.lifespan_context(lifespan_app):
        await asyncio.wait_for(started.wait(), timeout=1)
    assert stopped.is_set()


async def test_concurrent_starts_are_serialized_and_attempt_quota_is_enforced(
    app,
    client,
    db_session,
) -> None:
    app.state.settings = app.state.settings.model_copy(
        update={"submit_grace_seconds": 60, "enable_sweeper": False}
    )
    student, headers = await create_user(db_session, app)
    quiz, _, _ = await create_published_quiz(db_session, max_attempts=1)

    first, second = await asyncio.gather(
        client.post(f"/api/quizzes/{quiz.id}/start", headers=headers),
        client.post(f"/api/quizzes/{quiz.id}/start", headers=headers),
    )
    assert first.status_code == second.status_code == 200
    assert first.json()["attempt_id"] == second.json()["attempt_id"]
    active_count = await db_session.scalar(
        select(func.count(Attempt.id)).where(
            Attempt.user_id == student.id,
            Attempt.quiz_id == quiz.id,
            Attempt.status == AttemptStatus.IN_PROGRESS,
        )
    )
    assert active_count == 1

    submitted = await client.post(
        f"/api/attempts/{first.json()['attempt_id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    first_retry, second_retry = await asyncio.gather(
        client.post(f"/api/quizzes/{quiz.id}/start", headers=headers),
        client.post(f"/api/quizzes/{quiz.id}/start", headers=headers),
    )
    assert first_retry.status_code == second_retry.status_code == 409
