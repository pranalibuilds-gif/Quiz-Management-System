from collections import defaultdict
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.attempt import Attempt
from app.models.category import Category
from app.models.enums import AttemptStatus, QuizStatus
from app.models.quiz import Option, Question, Quiz, QuizVersion
from app.schemas.question import (
    OptionAdminOut,
    OptionStudentOut,
    QuestionAdminOut,
    QuestionStudentOut,
)
from app.schemas.quiz import (
    QuizAdminOut,
    QuizCreate,
    QuizStudentDetailOut,
    QuizStudentListOut,
    QuizUpdate,
)

FINALIZED_STATUSES = (AttemptStatus.COMPLETED, AttemptStatus.EXPIRED)


def _admin_question(
    question: Question,
    options: list[Option],
) -> QuestionAdminOut:
    return QuestionAdminOut(
        id=question.id,
        question_text=question.question_text,
        marks=question.marks,
        explanation=question.explanation,
        difficulty=question.difficulty,
        order_index=question.order_index,
        options=[
            OptionAdminOut(
                id=option.id,
                option_text=option.option_text,
                is_correct=option.is_correct,
                order_index=option.order_index,
            )
            for option in options
        ],
    )


async def _admin_outputs(
    session: AsyncSession,
    quiz_rows: list[tuple[Quiz, str]],
) -> list[QuizAdminOut]:
    if not quiz_rows:
        return []
    quiz_ids = [quiz.id for quiz, _ in quiz_rows]
    questions = (
        await session.scalars(
            select(Question)
            .where(Question.quiz_id.in_(quiz_ids))
            .order_by(Question.quiz_id, Question.order_index, Question.id)
        )
    ).all()
    options = (
        (
            await session.scalars(
                select(Option)
                .where(Option.question_id.in_([question.id for question in questions]))
                .order_by(Option.question_id, Option.order_index, Option.id)
            )
        ).all()
        if questions
        else []
    )
    options_by_question: dict[UUID, list[Option]] = defaultdict(list)
    for option in options:
        options_by_question[option.question_id].append(option)
    questions_by_quiz: dict[UUID, list[QuestionAdminOut]] = defaultdict(list)
    for question in questions:
        questions_by_quiz[question.quiz_id].append(
            _admin_question(question, options_by_question[question.id])
        )

    return [
        QuizAdminOut(
            id=quiz.id,
            title=quiz.title,
            description=quiz.description,
            category_id=quiz.category_id,
            category_name=category_name,
            difficulty=quiz.difficulty,
            duration_minutes=quiz.duration_minutes,
            passing_percentage=quiz.passing_percentage,
            negative_mark_penalty=quiz.negative_mark_penalty,
            max_attempts=quiz.max_attempts,
            thumbnail_url=quiz.thumbnail_url,
            status=quiz.status,
            starts_at=quiz.starts_at,
            ends_at=quiz.ends_at,
            current_version_id=quiz.current_version_id,
            question_count=len(questions_by_quiz[quiz.id]),
            total_marks=sum(question.marks for question in questions_by_quiz[quiz.id]),
            questions=questions_by_quiz[quiz.id],
        )
        for quiz, category_name in quiz_rows
    ]


async def list_admin_quizzes(session: AsyncSession) -> list[QuizAdminOut]:
    rows = (
        await session.execute(
            select(Quiz, Category.name)
            .join(Category, Category.id == Quiz.category_id)
            .order_by(Quiz.created_at.desc(), Quiz.id)
        )
    ).all()
    return await _admin_outputs(session, [(quiz, category_name) for quiz, category_name in rows])


async def get_admin_quiz(session: AsyncSession, quiz_id: UUID) -> QuizAdminOut:
    row = (
        await session.execute(
            select(Quiz, Category.name)
            .join(Category, Category.id == Quiz.category_id)
            .where(Quiz.id == quiz_id)
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Quiz not found.")
    outputs = await _admin_outputs(session, [(row[0], row[1])])
    return outputs[0]


async def create_quiz(session: AsyncSession, payload: QuizCreate) -> QuizAdminOut:
    category_exists = await session.scalar(
        select(Category.id).where(Category.id == payload.category_id)
    )
    if category_exists is None:
        raise NotFoundError("Category not found.")
    quiz = Quiz(
        title=payload.title,
        description=payload.description,
        category_id=payload.category_id,
        difficulty=payload.difficulty,
        duration_minutes=payload.duration_minutes,
        passing_percentage=payload.passing_percentage,
        negative_mark_penalty=payload.negative_mark_penalty,
        max_attempts=payload.max_attempts,
        thumbnail_url=str(payload.thumbnail_url) if payload.thumbnail_url else None,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        status=QuizStatus.DRAFT,
    )
    session.add(quiz)
    await session.commit()
    return await get_admin_quiz(session, quiz.id)


async def update_quiz(
    session: AsyncSession,
    quiz_id: UUID,
    payload: QuizUpdate,
) -> QuizAdminOut:
    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update())
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    if quiz.status == QuizStatus.PUBLISHED:
        raise ConflictError("Unpublish the quiz before modifying quiz settings.")
    category_exists = await session.scalar(
        select(Category.id).where(Category.id == payload.category_id)
    )
    if category_exists is None:
        raise NotFoundError("Category not found.")
    quiz.title = payload.title
    quiz.description = payload.description
    quiz.category_id = payload.category_id
    quiz.difficulty = payload.difficulty
    quiz.duration_minutes = payload.duration_minutes
    quiz.passing_percentage = payload.passing_percentage
    quiz.negative_mark_penalty = payload.negative_mark_penalty
    quiz.max_attempts = payload.max_attempts
    quiz.thumbnail_url = str(payload.thumbnail_url) if payload.thumbnail_url else None
    quiz.starts_at = payload.starts_at
    quiz.ends_at = payload.ends_at
    await session.commit()
    return await get_admin_quiz(session, quiz_id)


def _version_matches(
    version: QuizVersion | None,
    quiz: Quiz,
    category_name: str,
    questions_snapshot: dict[str, Any],
) -> bool:
    return bool(
        version is not None
        and version.title == quiz.title
        and version.description == quiz.description
        and version.category_id == quiz.category_id
        and version.category_name == category_name
        and version.difficulty == quiz.difficulty
        and version.duration_minutes == quiz.duration_minutes
        and version.passing_percentage == quiz.passing_percentage
        and version.negative_mark_penalty == quiz.negative_mark_penalty
        and version.max_attempts == quiz.max_attempts
        and version.questions_snapshot == questions_snapshot
    )


async def publish_quiz(
    session: AsyncSession,
    quiz: Quiz,
    category_name: str,
) -> None:
    question_rows = (
        await session.scalars(
            select(Question)
            .where(Question.quiz_id == quiz.id)
            .order_by(Question.order_index, Question.id)
        )
    ).all()
    if not question_rows:
        raise ValidationError("A quiz must contain at least one valid question before publishing.")
    option_rows = (
        await session.scalars(
            select(Option)
            .where(Option.question_id.in_([question.id for question in question_rows]))
            .order_by(Option.question_id, Option.order_index, Option.id)
        )
    ).all()
    options_by_question: dict[UUID, list[Option]] = defaultdict(list)
    for option in option_rows:
        options_by_question[option.question_id].append(option)

    snapshot_questions: list[dict[str, Any]] = []
    for question in question_rows:
        options = options_by_question[question.id]
        if question.marks < 1:
            raise ValidationError("Every question must have at least one mark.")
        if len(options) < 2:
            raise ValidationError("Every question must have at least two options.")
        if sum(option.is_correct for option in options) != 1:
            raise ValidationError("Every question must have exactly one correct option.")
        snapshot_questions.append(
            {
                "id": str(question.id),
                "question_text": question.question_text,
                "marks": question.marks,
                "explanation": question.explanation,
                "difficulty": question.difficulty.value,
                "order_index": question.order_index,
                "options": [
                    {
                        "id": str(option.id),
                        "option_text": option.option_text,
                        "is_correct": option.is_correct,
                        "order_index": option.order_index,
                    }
                    for option in options
                ],
            }
        )

    questions_snapshot: dict[str, Any] = {"questions": snapshot_questions}
    current_version = (
        await session.scalar(select(QuizVersion).where(QuizVersion.id == quiz.current_version_id))
        if quiz.current_version_id
        else None
    )
    if not _version_matches(current_version, quiz, category_name, questions_snapshot):
        latest_version = await session.scalar(
            select(func.max(QuizVersion.version_number)).where(QuizVersion.quiz_id == quiz.id)
        )
        version = QuizVersion(
            quiz_id=quiz.id,
            version_number=(latest_version or 0) + 1,
            title=quiz.title,
            description=quiz.description,
            category_id=quiz.category_id,
            category_name=category_name,
            difficulty=quiz.difficulty,
            duration_minutes=quiz.duration_minutes,
            passing_percentage=quiz.passing_percentage,
            negative_mark_penalty=quiz.negative_mark_penalty,
            max_attempts=quiz.max_attempts,
            questions_snapshot=questions_snapshot,
        )
        session.add(version)
        await session.flush()
        quiz.current_version_id = version.id


async def update_quiz_status(
    session: AsyncSession,
    quiz_id: UUID,
    target_status: QuizStatus,
) -> QuizAdminOut:
    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update())
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    if quiz.status == target_status:
        if target_status == QuizStatus.PUBLISHED:
            category_name = await session.scalar(
                select(Category.name).where(Category.id == quiz.category_id)
            )
            if category_name is None:
                raise NotFoundError("Category not found.")
            await publish_quiz(session, quiz, category_name)
            await session.commit()
        return await get_admin_quiz(session, quiz_id)

    if target_status == QuizStatus.PUBLISHED:
        if quiz.status not in (QuizStatus.DRAFT, QuizStatus.UNPUBLISHED):
            raise ConflictError("This quiz cannot be published from its current status.")
        category_name = await session.scalar(
            select(Category.name).where(Category.id == quiz.category_id)
        )
        if category_name is None:
            raise NotFoundError("Category not found.")
        await publish_quiz(session, quiz, category_name)
        quiz.status = QuizStatus.PUBLISHED
    elif target_status == QuizStatus.UNPUBLISHED:
        if quiz.status != QuizStatus.PUBLISHED:
            raise ConflictError("Only a published quiz can be unpublished.")
        quiz.status = QuizStatus.UNPUBLISHED
    elif target_status == QuizStatus.DRAFT:
        if quiz.status != QuizStatus.UNPUBLISHED:
            raise ConflictError("Only an unpublished quiz can be moved to draft.")
        quiz.status = QuizStatus.DRAFT
    await session.commit()
    return await get_admin_quiz(session, quiz_id)


async def delete_quiz(session: AsyncSession, quiz_id: UUID) -> None:
    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update())
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    if quiz.status == QuizStatus.PUBLISHED:
        raise ConflictError("Unpublish the quiz before deleting it.")
    has_attempts = await session.scalar(
        select(Attempt.id).where(Attempt.quiz_id == quiz_id).limit(1)
    )
    if has_attempts is not None:
        raise ConflictError("Quizzes with attempts cannot be deleted.")
    has_versions = await session.scalar(
        select(QuizVersion.id).where(QuizVersion.quiz_id == quiz_id).limit(1)
    )
    if has_versions is not None:
        raise ConflictError("Quizzes with published versions cannot be deleted.")
    await session.delete(quiz)
    await session.commit()


def _student_questions(snapshot: dict[str, Any]) -> list[QuestionStudentOut]:
    return [
        QuestionStudentOut(
            id=question["id"],
            question_text=question["question_text"],
            marks=question["marks"],
            difficulty=question["difficulty"],
            order_index=question["order_index"],
            options=[
                OptionStudentOut(
                    id=option["id"],
                    option_text=option["option_text"],
                    order_index=option["order_index"],
                )
                for option in question["options"]
            ],
        )
        for question in snapshot["questions"]
    ]


def _student_question_stats(quiz_id_column):
    return (
        select(
            Question.quiz_id.label("quiz_id"),
            func.count(Question.id).label("question_count"),
            func.coalesce(func.sum(Question.marks), 0).label("total_marks"),
        )
        .group_by(Question.quiz_id)
        .subquery()
    )


def _popularity_stats():
    return (
        select(
            Attempt.quiz_id.label("quiz_id"),
            func.count(Attempt.id).label("popularity"),
        )
        .where(Attempt.status.in_(FINALIZED_STATUSES))
        .group_by(Attempt.quiz_id)
        .subquery()
    )


async def list_student_quizzes(
    session: AsyncSession,
    *,
    search: str | None,
    category_id: UUID | None,
    difficulty,
    min_duration: int | None,
    max_duration: int | None,
    sort: Literal["newest", "popularity"],
) -> list[QuizStudentListOut]:
    if min_duration is not None and max_duration is not None and min_duration > max_duration:
        raise ValidationError("Minimum duration cannot exceed maximum duration.")
    db_now = await session.scalar(select(func.clock_timestamp()))
    question_stats = _student_question_stats(Quiz.id)
    popularity = _popularity_stats()
    conditions = [
        Quiz.status == QuizStatus.PUBLISHED,
        or_(Quiz.starts_at.is_(None), Quiz.starts_at <= db_now),
        or_(Quiz.ends_at.is_(None), Quiz.ends_at >= db_now),
    ]
    if category_id is not None:
        conditions.append(QuizVersion.category_id == category_id)
    if difficulty is not None:
        conditions.append(QuizVersion.difficulty == difficulty)
    if min_duration is not None:
        conditions.append(QuizVersion.duration_minutes >= min_duration)
    if max_duration is not None:
        conditions.append(QuizVersion.duration_minutes <= max_duration)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(QuizVersion.title.ilike(pattern), QuizVersion.category_name.ilike(pattern))
        )

    statement = (
        select(
            Quiz,
            QuizVersion,
            func.coalesce(question_stats.c.question_count, 0),
            func.coalesce(question_stats.c.total_marks, 0),
            func.coalesce(popularity.c.popularity, 0),
        )
        .join(QuizVersion, QuizVersion.id == Quiz.current_version_id)
        .outerjoin(question_stats, question_stats.c.quiz_id == Quiz.id)
        .outerjoin(popularity, popularity.c.quiz_id == Quiz.id)
        .where(*conditions)
    )
    if sort == "popularity":
        statement = statement.order_by(
            func.coalesce(popularity.c.popularity, 0).desc(),
            Quiz.created_at.desc(),
            Quiz.id,
        )
    else:
        statement = statement.order_by(Quiz.created_at.desc(), Quiz.id)
    rows = (await session.execute(statement)).all()
    return [
        QuizStudentListOut(
            id=quiz.id,
            title=version.title,
            description=version.description,
            category_id=version.category_id,
            category_name=version.category_name,
            difficulty=version.difficulty,
            duration_minutes=version.duration_minutes,
            passing_percentage=version.passing_percentage,
            negative_mark_penalty=version.negative_mark_penalty,
            max_attempts=version.max_attempts,
            thumbnail_url=quiz.thumbnail_url,
            question_count=question_count,
            total_marks=total_marks,
            popularity=popularity_count,
            created_at=quiz.created_at,
        )
        for quiz, version, question_count, total_marks, popularity_count in rows
    ]


async def get_student_quiz_detail(
    session: AsyncSession,
    quiz_id: UUID,
    user_id: UUID,
) -> QuizStudentDetailOut:
    db_now = await session.scalar(select(func.clock_timestamp()))
    row = (
        await session.execute(
            select(Quiz, QuizVersion)
            .join(QuizVersion, QuizVersion.id == Quiz.current_version_id)
            .where(
                Quiz.id == quiz_id,
                Quiz.status == QuizStatus.PUBLISHED,
                or_(Quiz.starts_at.is_(None), Quiz.starts_at <= db_now),
                or_(Quiz.ends_at.is_(None), Quiz.ends_at >= db_now),
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Quiz not found.")
    quiz, version = row
    attempt_rows = (
        await session.execute(
            select(Attempt.status, Attempt.id).where(
                Attempt.user_id == user_id, Attempt.quiz_id == quiz_id
            )
        )
    ).all()
    attempts_used = sum(status in FINALIZED_STATUSES for status, _ in attempt_rows)
    active_attempt_id = next(
        (attempt_id for status, attempt_id in attempt_rows if status == AttemptStatus.IN_PROGRESS),
        None,
    )
    questions = _student_questions(version.questions_snapshot)
    return QuizStudentDetailOut(
        id=quiz.id,
        title=version.title,
        description=version.description,
        category_id=version.category_id,
        category_name=version.category_name,
        difficulty=version.difficulty,
        duration_minutes=version.duration_minutes,
        passing_percentage=version.passing_percentage,
        negative_mark_penalty=version.negative_mark_penalty,
        max_attempts=version.max_attempts,
        thumbnail_url=quiz.thumbnail_url,
        question_count=len(questions),
        total_marks=sum(question.marks for question in questions),
        popularity=await session.scalar(
            select(func.count(Attempt.id)).where(
                Attempt.quiz_id == quiz_id,
                Attempt.status.in_(FINALIZED_STATUSES),
            )
        )
        or 0,
        created_at=quiz.created_at,
        starts_at=quiz.starts_at,
        ends_at=quiz.ends_at,
        attempts_used=attempts_used,
        attempts_remaining=max(0, version.max_attempts - attempts_used),
        has_active_attempt=active_attempt_id is not None,
        active_attempt_id=active_attempt_id,
        questions=questions,
    )
