from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.attempt import Attempt
from app.models.enums import AttemptStatus, UserRole, UserStatus
from app.models.quiz import QuizVersion
from app.models.user import User

ADMIN_PASSWORD = "Secur3-Quiz-Admin!"
STUDENT_PASSWORD = "Secur3-Quiz-Student!"


async def create_admin(session: AsyncSession) -> User:
    admin = User(
        name="Quiz Admin",
        email="quiz-admin@example.com",
        password_hash=await run_in_threadpool(hash_password, ADMIN_PASSWORD),
        role=UserRole.ADMIN,
        status=UserStatus.ACTIVE,
    )
    session.add(admin)
    await session.commit()
    return admin


async def create_student(session: AsyncSession) -> User:
    student = User(
        name="Quiz Student",
        email="quiz-student@example.com",
        password_hash=await run_in_threadpool(hash_password, STUDENT_PASSWORD),
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(student)
    await session.commit()
    return student


async def login(client, email: str, password: str) -> str:
    response = await client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def create_category(client, admin_headers, name: str) -> dict:
    response = await client.post(
        "/api/categories",
        json={"name": name, "description": f"{name} category"},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def quiz_payload(category_id: str, **overrides) -> dict:
    payload = {
        "title": f"Quiz {uuid4().hex[:8]}",
        "description": "Assessment description",
        "category_id": category_id,
        "difficulty": "MEDIUM",
        "duration_minutes": 20,
        "passing_percentage": 70,
        "max_attempts": 2,
        "thumbnail_url": "https://example.com/thumbnail.png",
        "starts_at": None,
        "ends_at": None,
    }
    payload.update(overrides)
    return payload


async def create_quiz(client, admin_headers, category_id: str, **overrides) -> dict:
    response = await client.post(
        "/api/quizzes",
        json=quiz_payload(category_id, **overrides),
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def add_question(
    client,
    admin_headers,
    quiz_id: str,
    *,
    question_text: str = "Which option is correct?",
    correct_index: int = 0,
) -> dict:
    options = [
        {"option_text": "Option A", "is_correct": correct_index == 0},
        {"option_text": "Option B", "is_correct": correct_index == 1},
        {"option_text": "Option C", "is_correct": correct_index == 2},
    ]
    response = await client.post(
        f"/api/quizzes/{quiz_id}/questions",
        json={
            "question_text": question_text,
            "marks": 5,
            "explanation": "The correct answer is explained here.",
            "difficulty": "MEDIUM",
            "options": options,
        },
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def publish_quiz(client, admin_headers, quiz_id: str) -> dict:
    response = await client.patch(
        f"/api/quizzes/{quiz_id}/status",
        json={"status": "PUBLISHED"},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def seed_completed_attempts(
    session: AsyncSession,
    user_id: UUID,
    quiz_id: UUID,
    version_id: UUID,
    count: int,
) -> None:
    now = datetime.now(UTC)
    session.add_all(
        [
            Attempt(
                quiz_id=quiz_id,
                quiz_version_id=version_id,
                user_id=user_id,
                status=AttemptStatus.COMPLETED,
                question_order=[],
                option_orders={},
                score=5,
                total_marks=5,
                percentage=100,
                correct_count=1,
                incorrect_count=0,
                unanswered_count=0,
                started_at=now - timedelta(minutes=2),
                expires_at=now + timedelta(minutes=18),
                completed_at=now - timedelta(minutes=1),
                finalized_at=now - timedelta(minutes=1),
            )
            for _ in range(count)
        ]
    )
    await session.commit()


@pytest.mark.asyncio
async def test_category_crud_duplicate_names_and_referenced_delete_conflict(
    client,
    db_session,
) -> None:
    admin = await create_admin(db_session)
    headers = bearer(await login(client, admin.email, ADMIN_PASSWORD))
    category = await create_category(client, headers, "Science")

    duplicate = await client.post(
        "/api/categories",
        json={"name": "  science  "},
        headers=headers,
    )
    assert duplicate.status_code == 409

    created_quiz = await create_quiz(client, headers, category["id"])
    listed = await client.get("/api/categories")
    assert listed.status_code == 200
    assert next(item for item in listed.json() if item["id"] == category["id"])["quiz_count"] == 1

    update = await client.put(
        f"/api/categories/{category['id']}",
        json={"name": "Natural Science", "description": "Renamed"},
        headers=headers,
    )
    assert update.status_code == 200
    assert update.json()["name"] == "Natural Science"

    blocked_delete = await client.delete(
        f"/api/categories/{category['id']}",
        headers=headers,
    )
    assert blocked_delete.status_code == 409

    quiz_delete = await client.delete(
        f"/api/quizzes/{created_quiz['id']}",
        headers=headers,
    )
    assert quiz_delete.status_code == 204
    category_delete = await client.delete(
        f"/api/categories/{category['id']}",
        headers=headers,
    )
    assert category_delete.status_code == 204


@pytest.mark.asyncio
async def test_publish_requires_valid_questions_and_published_content_is_locked(
    client,
    db_session,
) -> None:
    admin = await create_admin(db_session)
    headers = bearer(await login(client, admin.email, ADMIN_PASSWORD))
    category = await create_category(client, headers, "Programming")
    quiz = await create_quiz(client, headers, category["id"])
    quiz_id = quiz["id"]

    empty_publish = await client.patch(
        f"/api/quizzes/{quiz_id}/status",
        json={"status": "PUBLISHED"},
        headers=headers,
    )
    assert empty_publish.status_code == 400

    too_few_options = await client.post(
        f"/api/quizzes/{quiz_id}/questions",
        json={
            "question_text": "Not enough options",
            "marks": 1,
            "options": [{"option_text": "Only", "is_correct": True}],
        },
        headers=headers,
    )
    assert too_few_options.status_code == 422

    invalid_correct_answers = await client.post(
        f"/api/quizzes/{quiz_id}/questions",
        json={
            "question_text": "Two right answers",
            "marks": 1,
            "options": [
                {"option_text": "A", "is_correct": True},
                {"option_text": "B", "is_correct": True},
            ],
        },
        headers=headers,
    )
    assert invalid_correct_answers.status_code == 422

    invalid_marks = await client.post(
        f"/api/quizzes/{quiz_id}/questions",
        json={
            "question_text": "No marks",
            "marks": 0,
            "options": [
                {"option_text": "A", "is_correct": True},
                {"option_text": "B", "is_correct": False},
            ],
        },
        headers=headers,
    )
    assert invalid_marks.status_code == 422

    question = await add_question(client, headers, quiz_id)
    published = await publish_quiz(client, headers, quiz_id)
    assert published["status"] == "PUBLISHED"
    assert published["current_version_id"]
    assert published["questions"][0]["explanation"]
    assert any(option["is_correct"] for option in published["questions"][0]["options"])

    edited_quiz = quiz_payload(category["id"], title="Updated Published Quiz")
    quiz_mutation = await client.put(
        f"/api/quizzes/{quiz_id}",
        json=edited_quiz,
        headers=headers,
    )
    assert quiz_mutation.status_code == 409
    question_mutation = await client.put(
        f"/api/questions/{question['id']}",
        json={"question_text": "Cannot edit while published"},
        headers=headers,
    )
    assert question_mutation.status_code == 409
    question_creation = await client.post(
        f"/api/quizzes/{quiz_id}/questions",
        json={
            "question_text": "Cannot add while published",
            "marks": 1,
            "options": [
                {"option_text": "A", "is_correct": True},
                {"option_text": "B", "is_correct": False},
            ],
        },
        headers=headers,
    )
    assert question_creation.status_code == 409
    question_deletion = await client.delete(
        f"/api/questions/{question['id']}",
        headers=headers,
    )
    assert question_deletion.status_code == 409


@pytest.mark.asyncio
async def test_snapshot_republish_creates_new_version_and_preserves_old_content(
    client,
    db_session,
) -> None:
    admin = await create_admin(db_session)
    headers = bearer(await login(client, admin.email, ADMIN_PASSWORD))
    original_category = await create_category(client, headers, "Backend")
    revised_category = await create_category(client, headers, "Infrastructure")
    quiz = await create_quiz(client, headers, original_category["id"])
    question = await add_question(
        client,
        headers,
        quiz["id"],
        question_text="Original prompt",
        correct_index=0,
    )
    first_publish = await publish_quiz(client, headers, quiz["id"])
    first_version_id = UUID(first_publish["current_version_id"])
    first_snapshot = await db_session.get(QuizVersion, first_version_id)
    assert first_snapshot is not None
    original_tree = first_snapshot.questions_snapshot
    assert first_snapshot.category_id == UUID(original_category["id"])
    assert first_snapshot.category_name == "Backend"
    assert original_tree["questions"][0]["question_text"] == "Original prompt"

    unpublish = await client.patch(
        f"/api/quizzes/{quiz['id']}/status",
        json={"status": "UNPUBLISHED"},
        headers=headers,
    )
    assert unpublish.status_code == 200
    changed_options = [
        {
            "id": option["id"],
            "option_text": option["option_text"],
            "is_correct": index == 1,
        }
        for index, option in enumerate(question["options"])
    ]
    question_update = await client.put(
        f"/api/questions/{question['id']}",
        json={
            "question_text": "Updated prompt",
            "options": changed_options,
        },
        headers=headers,
    )
    assert question_update.status_code == 200, question_update.text
    updated_payload = quiz_payload(
        revised_category["id"],
        title=quiz["title"],
        description=quiz["description"],
    )
    quiz_update = await client.put(
        f"/api/quizzes/{quiz['id']}",
        json=updated_payload,
        headers=headers,
    )
    assert quiz_update.status_code == 200, quiz_update.text
    second_publish = await publish_quiz(client, headers, quiz["id"])
    second_version_id = UUID(second_publish["current_version_id"])
    assert second_version_id != first_version_id

    await db_session.refresh(first_snapshot)
    second_snapshot = await db_session.get(QuizVersion, second_version_id)
    assert first_snapshot.version_number == 1
    assert first_snapshot.category_id == UUID(original_category["id"])
    assert first_snapshot.category_name == "Backend"
    assert first_snapshot.questions_snapshot == original_tree
    assert first_snapshot.questions_snapshot["questions"][0]["question_text"] == "Original prompt"
    assert first_snapshot.questions_snapshot["questions"][0]["options"][0]["is_correct"] is True
    assert second_snapshot is not None
    assert second_snapshot.version_number == 2
    assert second_snapshot.category_id == UUID(revised_category["id"])
    assert second_snapshot.category_name == "Infrastructure"
    assert second_snapshot.questions_snapshot["questions"][0]["question_text"] == "Updated prompt"
    assert second_snapshot.questions_snapshot["questions"][0]["options"][1]["is_correct"] is True

    await client.patch(
        f"/api/quizzes/{quiz['id']}/status",
        json={"status": "UNPUBLISHED"},
        headers=headers,
    )
    unchanged_republish = await publish_quiz(client, headers, quiz["id"])
    assert unchanged_republish["current_version_id"] == str(second_version_id)
    versions = (
        await db_session.scalars(select(QuizVersion).where(QuizVersion.quiz_id == UUID(quiz["id"])))
    ).all()
    assert len(versions) == 2


@pytest.mark.asyncio
async def test_thumbnail_and_schedule_inputs_are_validated(client, db_session) -> None:
    admin = await create_admin(db_session)
    headers = bearer(await login(client, admin.email, ADMIN_PASSWORD))
    category = await create_category(client, headers, "Validation")

    bad_thumbnail = await client.post(
        "/api/quizzes",
        json=quiz_payload(category["id"], thumbnail_url="javascript:alert(1)"),
        headers=headers,
    )
    assert bad_thumbnail.status_code == 422

    naive_schedule = await client.post(
        "/api/quizzes",
        json=quiz_payload(category["id"], starts_at="2035-01-01T10:00:00"),
        headers=headers,
    )
    assert naive_schedule.status_code == 422

    reversed_window = await client.post(
        "/api/quizzes",
        json=quiz_payload(
            category["id"],
            starts_at="2035-01-02T10:00:00+02:00",
            ends_at="2035-01-01T10:00:00+00:00",
        ),
        headers=headers,
    )
    assert reversed_window.status_code == 422


@pytest.mark.asyncio
async def test_student_discovery_filters_schedules_popularity_and_zero_leak(
    client,
    db_session,
) -> None:
    admin = await create_admin(db_session)
    student = await create_student(db_session)
    admin_headers = bearer(await login(client, admin.email, ADMIN_PASSWORD))
    student_headers = bearer(await login(client, student.email, STUDENT_PASSWORD))
    category = await create_category(client, admin_headers, "Python")
    valid_a = await create_quiz(
        client,
        admin_headers,
        category["id"],
        title="Python Basics",
        difficulty="EASY",
        duration_minutes=10,
    )
    question_a = await add_question(
        client,
        admin_headers,
        valid_a["id"],
        question_text="Python secret answer",
    )
    published_a = await publish_quiz(client, admin_headers, valid_a["id"])
    valid_b = await create_quiz(
        client,
        admin_headers,
        category["id"],
        title="Python Advanced",
        difficulty="HARD",
        duration_minutes=30,
    )
    await add_question(client, admin_headers, valid_b["id"])
    published_b = await publish_quiz(client, admin_headers, valid_b["id"])

    future_quiz = await create_quiz(
        client,
        admin_headers,
        category["id"],
        starts_at=(datetime.now(UTC) + timedelta(days=2)).isoformat(),
        ends_at=(datetime.now(UTC) + timedelta(days=3)).isoformat(),
    )
    await add_question(client, admin_headers, future_quiz["id"])
    await publish_quiz(client, admin_headers, future_quiz["id"])
    expired_quiz = await create_quiz(
        client,
        admin_headers,
        category["id"],
        starts_at=(datetime.now(UTC) - timedelta(days=3)).isoformat(),
        ends_at=(datetime.now(UTC) - timedelta(days=2)).isoformat(),
    )
    await add_question(client, admin_headers, expired_quiz["id"])
    await publish_quiz(client, admin_headers, expired_quiz["id"])
    draft_quiz = await create_quiz(client, admin_headers, category["id"])

    version_a = await db_session.get(QuizVersion, UUID(published_a["current_version_id"]))
    version_b = await db_session.get(QuizVersion, UUID(published_b["current_version_id"]))
    assert version_a is not None and version_b is not None
    await seed_completed_attempts(
        db_session,
        student.id,
        UUID(valid_a["id"]),
        version_a.id,
        2,
    )
    await seed_completed_attempts(
        db_session,
        student.id,
        UUID(valid_b["id"]),
        version_b.id,
        1,
    )

    listing = await client.get("/api/quizzes", headers=student_headers)
    assert listing.status_code == 200, listing.text
    listed_ids = [item["id"] for item in listing.json()]
    assert listed_ids == [valid_b["id"], valid_a["id"]]
    assert future_quiz["id"] not in listed_ids
    assert expired_quiz["id"] not in listed_ids
    assert draft_quiz["id"] not in listed_ids

    filters = await client.get(
        "/api/quizzes",
        params={
            "search": "Python",
            "category_id": category["id"],
            "difficulty": "EASY",
            "min_duration": 5,
            "max_duration": 15,
        },
        headers=student_headers,
    )
    assert filters.status_code == 200
    assert [item["id"] for item in filters.json()] == [valid_a["id"]]

    popularity = await client.get(
        "/api/quizzes",
        params={"sort": "popularity"},
        headers=student_headers,
    )
    assert popularity.status_code == 200
    assert [item["id"] for item in popularity.json()] == [valid_a["id"], valid_b["id"]]

    student_detail = await client.get(
        f"/api/quizzes/{valid_a['id']}",
        headers=student_headers,
    )
    assert student_detail.status_code == 200
    detail_json = student_detail.json()
    assert detail_json["attempts_used"] == 2
    assert detail_json["attempts_remaining"] == 0
    assert not detail_json["has_active_attempt"]
    assert "explanation" not in detail_json["questions"][0]
    assert all(
        "is_correct" not in option
        for question in detail_json["questions"]
        for option in question["options"]
    )
    assert question_a["explanation"]
    admin_detail = await client.get(
        f"/api/quizzes/{valid_a['id']}",
        headers=admin_headers,
    )
    assert admin_detail.status_code == 200
    assert admin_detail.json()["questions"][0]["explanation"]
    assert any(option["is_correct"] for option in admin_detail.json()["questions"][0]["options"])

    hidden_draft = await client.get(
        f"/api/quizzes/{draft_quiz['id']}",
        headers=student_headers,
    )
    assert hidden_draft.status_code == 404


@pytest.mark.asyncio
async def test_unpublishing_allows_question_edits_and_republishing_updates_snapshot(
    client,
    db_session,
) -> None:
    admin = await create_admin(db_session)
    headers = bearer(await login(client, admin.email, ADMIN_PASSWORD))
    category = await create_category(client, headers, "Editing")
    quiz = await create_quiz(client, headers, category["id"])
    question = await add_question(client, headers, quiz["id"])
    original = await publish_quiz(client, headers, quiz["id"])

    unpublish = await client.patch(
        f"/api/quizzes/{quiz['id']}/status",
        json={"status": "UNPUBLISHED"},
        headers=headers,
    )
    assert unpublish.status_code == 200
    changed = await client.put(
        f"/api/questions/{question['id']}",
        json={"question_text": "Edited after unpublishing"},
        headers=headers,
    )
    assert changed.status_code == 200
    republished = await publish_quiz(client, headers, quiz["id"])
    assert republished["current_version_id"] != original["current_version_id"]
