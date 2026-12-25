import math
import random
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.attempt import Attempt, AttemptAnswer
from app.models.certificate import Certificate
from app.models.enums import AttemptStatus, QuizStatus, UserRole
from app.models.quiz import Quiz, QuizVersion
from app.models.user import User
from app.schemas.attempt import (
    ActiveAttemptOptionOut,
    ActiveAttemptOut,
    ActiveAttemptQuestionOut,
    AttemptResultOptionOut,
    AttemptResultOut,
    AttemptResultQuestionOut,
    AttemptSummaryOut,
    SaveAnswerRequest,
)
from app.services.certificate_service import issue_certificate_if_passed
from app.services.email_service import dispatch_attempt_notifications

FINALIZED_STATUSES = (AttemptStatus.COMPLETED, AttemptStatus.EXPIRED)


def _calculate_score(
    correct_marks: int,
    incorrect_count: int,
    penalty: Decimal,
    total_marks: int,
) -> tuple[Decimal, Decimal]:
    raw_score = Decimal(correct_marks) - (Decimal(incorrect_count) * penalty)
    final_score = max(Decimal("0.00"), raw_score).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    percentage = (
        (final_score / Decimal(total_marks) * Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if total_marks
        else Decimal("0.00")
    )
    percentage = min(Decimal("100.00"), max(Decimal("0.00"), percentage))
    return final_score, percentage


async def _database_now(session: AsyncSession) -> datetime:
    db_now = await session.scalar(select(func.clock_timestamp()))
    if db_now is None:
        raise RuntimeError("PostgreSQL did not return the database clock timestamp.")
    return db_now


def _grace_deadline(attempt: Attempt, settings: Settings) -> datetime:
    return attempt.expires_at + timedelta(seconds=settings.submit_grace_seconds)


async def _get_version(session: AsyncSession, attempt: Attempt) -> QuizVersion:
    version = await session.scalar(
        select(QuizVersion).where(
            QuizVersion.id == attempt.quiz_version_id,
            QuizVersion.quiz_id == attempt.quiz_id,
        )
    )
    if version is None:
        raise ConflictError("The quiz version for this attempt is unavailable.")
    return version


async def _get_answers(
    session: AsyncSession,
    attempt_id: UUID,
) -> dict[UUID, AttemptAnswer]:
    answers = (
        await session.scalars(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt_id))
    ).all()
    return {answer.question_id: answer for answer in answers}


def _question_index(version: QuizVersion) -> dict[UUID, dict[str, Any]]:
    try:
        questions = version.questions_snapshot["questions"]
        return {UUID(question["id"]): question for question in questions}
    except (KeyError, TypeError, ValueError) as exc:
        raise ConflictError("The quiz version contains an invalid question snapshot.") from exc


def _option_index(question: dict[str, Any]) -> dict[UUID, dict[str, Any]]:
    try:
        return {UUID(option["id"]): option for option in question["options"]}
    except (KeyError, TypeError, ValueError) as exc:
        raise ConflictError("The quiz version contains an invalid option snapshot.") from exc


async def _active_attempt_out(
    session: AsyncSession,
    attempt: Attempt,
    version: QuizVersion,
    db_now: datetime,
    settings: Settings,
) -> ActiveAttemptOut:
    questions_by_id = _question_index(version)
    answers = await _get_answers(session, attempt.id)
    questions: list[ActiveAttemptQuestionOut] = []
    try:
        for question_id_text in attempt.question_order:
            question_id = UUID(question_id_text)
            question = questions_by_id[question_id]
            option_orders = attempt.option_orders[question_id_text]
            options_by_id = _option_index(question)
            options = [
                ActiveAttemptOptionOut(
                    id=UUID(option_id_text),
                    option_text=options_by_id[UUID(option_id_text)]["option_text"],
                )
                for option_id_text in option_orders
            ]
            answer = answers.get(question_id)
            questions.append(
                ActiveAttemptQuestionOut(
                    id=question_id,
                    question_text=question["question_text"],
                    marks=question["marks"],
                    difficulty=question["difficulty"],
                    selected_option_id=answer.selected_option_id if answer else None,
                    options=options,
                )
            )
    except (KeyError, TypeError, ValueError) as exc:
        raise ConflictError("The attempt contains an invalid randomization snapshot.") from exc

    return ActiveAttemptOut(
        attempt_id=attempt.id,
        quiz_id=attempt.quiz_id,
        quiz_version_id=attempt.quiz_version_id,
        title=version.title,
        status=attempt.status,
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        server_now=db_now,
        remaining_seconds=max(0, math.ceil((attempt.expires_at - db_now).total_seconds())),
        is_submittable=db_now <= _grace_deadline(attempt, settings),
        questions=questions,
    )


def _summary_out(attempt: Attempt, version: QuizVersion) -> AttemptSummaryOut:
    time_taken = None
    if attempt.completed_at is not None:
        time_taken = max(0, int((attempt.completed_at - attempt.started_at).total_seconds()))
    passed = None
    if attempt.percentage is not None:
        passed = attempt.percentage >= version.passing_percentage
    return AttemptSummaryOut(
        attempt_id=attempt.id,
        quiz_id=attempt.quiz_id,
        quiz_version_id=attempt.quiz_version_id,
        title=version.title,
        status=attempt.status,
        score=attempt.score,
        total_marks=attempt.total_marks,
        percentage=attempt.percentage,
        passed=passed,
        correct_count=attempt.correct_count,
        incorrect_count=attempt.incorrect_count,
        unanswered_count=attempt.unanswered_count,
        time_taken_seconds=time_taken,
        started_at=attempt.started_at,
        completed_at=attempt.completed_at,
        finalized_at=attempt.finalized_at,
    )


async def _finalize_locked_attempt(
    session: AsyncSession,
    attempt: Attempt,
    version: QuizVersion,
    db_now: datetime,
    *,
    expired: bool,
) -> None:
    questions_by_id = _question_index(version)
    answers = await _get_answers(session, attempt.id)
    correct_count = 0
    incorrect_count = 0
    unanswered_count = 0

    for question_id, question in questions_by_id.items():
        answer = answers.get(question_id)
        if answer is None or answer.answered_at >= attempt.expires_at:
            unanswered_count += 1
            continue
        options_by_id = _option_index(question)
        try:
            selected_option = options_by_id[answer.selected_option_id]
        except KeyError as exc:
            raise ConflictError("An answer does not match the attempt's quiz snapshot.") from exc
        if selected_option["is_correct"]:
            correct_count += 1
        else:
            incorrect_count += 1

    correct_marks = sum(
        question["marks"]
        for question_id, question in questions_by_id.items()
        if (
            (answer := answers.get(question_id)) is not None
            and answer.answered_at < attempt.expires_at
            and _option_index(question)[answer.selected_option_id]["is_correct"]
        )
    )
    attempt.score, attempt.percentage = _calculate_score(
        correct_marks,
        incorrect_count,
        version.negative_mark_penalty,
        attempt.total_marks,
    )
    attempt.correct_count = correct_count
    attempt.incorrect_count = incorrect_count
    attempt.unanswered_count = unanswered_count
    attempt.status = AttemptStatus.EXPIRED if expired else AttemptStatus.COMPLETED
    attempt.completed_at = attempt.expires_at if expired else min(db_now, attempt.expires_at)
    attempt.finalized_at = db_now
    await session.flush()
    user = await session.scalar(select(User).where(User.id == attempt.user_id))
    if user is None:
        raise ConflictError("The attempt owner is unavailable.")
    await issue_certificate_if_passed(session, attempt, user, version, db_now)


async def _result_out(
    session: AsyncSession,
    attempt: Attempt,
    version: QuizVersion,
) -> AttemptResultOut:
    questions_by_id = _question_index(version)
    answers = await _get_answers(session, attempt.id)
    certificate = await session.scalar(
        select(Certificate).where(Certificate.attempt_id == attempt.id)
    )
    questions: list[AttemptResultQuestionOut] = []
    try:
        for question_id_text in attempt.question_order:
            question_id = UUID(question_id_text)
            question = questions_by_id[question_id]
            options_by_id = _option_index(question)
            option_ids = attempt.option_orders[question_id_text]
            correct_option_id = next(
                option_id for option_id, option in options_by_id.items() if option["is_correct"]
            )
            answer = answers.get(question_id)
            selected_option_id = (
                answer.selected_option_id
                if answer is not None and answer.answered_at < attempt.expires_at
                else None
            )
            questions.append(
                AttemptResultQuestionOut(
                    id=question_id,
                    question_text=question["question_text"],
                    marks=question["marks"],
                    selected_option_id=selected_option_id,
                    correct_option_id=correct_option_id,
                    is_correct=selected_option_id == correct_option_id,
                    explanation=question["explanation"],
                    options=[
                        AttemptResultOptionOut(
                            id=UUID(option_id_text),
                            option_text=options_by_id[UUID(option_id_text)]["option_text"],
                            is_correct=options_by_id[UUID(option_id_text)]["is_correct"],
                        )
                        for option_id_text in option_ids
                    ],
                )
            )
    except (KeyError, StopIteration, TypeError, ValueError) as exc:
        raise ConflictError("The attempt contains an invalid review snapshot.") from exc

    return AttemptResultOut(
        **_summary_out(attempt, version).model_dump(),
        certificate_id=certificate.id if certificate is not None else None,
        certificate_verification_code=(
            certificate.verification_code if certificate is not None else None
        ),
        certificate_status=(
            "REVOKED"
            if certificate is not None and certificate.revoked_at is not None
            else "VALID"
            if certificate is not None
            else None
        ),
        questions=questions,
    )


async def start_or_resume_attempt(
    session: AsyncSession,
    settings: Settings,
    student: User,
    quiz_id: UUID,
) -> ActiveAttemptOut:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": f"{student.id}:{quiz_id}"},
    )
    attempt = await session.scalar(
        select(Attempt)
        .where(
            Attempt.user_id == student.id,
            Attempt.quiz_id == quiz_id,
            Attempt.status == AttemptStatus.IN_PROGRESS,
        )
        .with_for_update()
    )

    expired_existing = False
    expired_attempt_id: UUID | None = None
    if attempt is not None:
        db_now = await _database_now(session)
        if db_now <= _grace_deadline(attempt, settings):
            version = await _get_version(session, attempt)
            response = await _active_attempt_out(session, attempt, version, db_now, settings)
            await session.commit()
            return response
        version = await _get_version(session, attempt)
        await _finalize_locked_attempt(
            session,
            attempt,
            version,
            db_now,
            expired=True,
        )
        expired_existing = True
        expired_attempt_id = attempt.id

    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update(read=True))
    db_now = await _database_now(session)
    if quiz is None or quiz.status != QuizStatus.PUBLISHED or quiz.current_version_id is None:
        if expired_existing:
            await session.commit()
            await dispatch_attempt_notifications(session, settings, expired_attempt_id)
        raise NotFoundError("Quiz not found.")
    if (quiz.starts_at is not None and db_now < quiz.starts_at) or (
        quiz.ends_at is not None and db_now > quiz.ends_at
    ):
        if expired_existing:
            await session.commit()
            await dispatch_attempt_notifications(session, settings, expired_attempt_id)
        raise NotFoundError("Quiz is not available.")

    finalized_count = await session.scalar(
        select(func.count(Attempt.id)).where(
            Attempt.user_id == student.id,
            Attempt.quiz_id == quiz_id,
            Attempt.status.in_(FINALIZED_STATUSES),
        )
    )
    if finalized_count is None:
        raise RuntimeError("PostgreSQL did not return the finalized attempt count.")
    if finalized_count >= quiz.max_attempts:
        if expired_existing:
            await session.commit()
            await dispatch_attempt_notifications(session, settings, expired_attempt_id)
        raise ConflictError("You have used all attempts allowed for this quiz.")

    version = await session.scalar(
        select(QuizVersion).where(
            QuizVersion.id == quiz.current_version_id,
            QuizVersion.quiz_id == quiz.id,
        )
    )
    if version is None:
        raise ConflictError("The published quiz version is unavailable.")
    question_ids = [str(question["id"]) for question in version.questions_snapshot["questions"]]
    randomizer = random.SystemRandom()
    randomizer.shuffle(question_ids)
    option_orders: dict[str, list[str]] = {}
    for question in version.questions_snapshot["questions"]:
        question_id = str(question["id"])
        option_ids = [str(option["id"]) for option in question["options"]]
        randomizer.shuffle(option_ids)
        option_orders[question_id] = option_ids

    attempt = Attempt(
        quiz_id=quiz.id,
        quiz_version_id=version.id,
        user_id=student.id,
        status=AttemptStatus.IN_PROGRESS,
        question_order=question_ids,
        option_orders=option_orders,
        total_marks=sum(question["marks"] for question in version.questions_snapshot["questions"]),
        started_at=db_now,
        expires_at=db_now + timedelta(minutes=version.duration_minutes),
    )
    session.add(attempt)
    await session.flush()
    response = await _active_attempt_out(session, attempt, version, db_now, settings)
    await session.commit()
    if expired_attempt_id is not None:
        await dispatch_attempt_notifications(session, settings, expired_attempt_id)
    return response


async def _owned_attempt_for_update(
    session: AsyncSession,
    attempt_id: UUID,
    user_id: UUID,
) -> Attempt:
    attempt = await session.scalar(
        select(Attempt)
        .where(Attempt.id == attempt_id, Attempt.user_id == user_id)
        .with_for_update()
    )
    if attempt is None:
        raise NotFoundError("Attempt not found.")
    return attempt


async def get_active_attempt(
    session: AsyncSession,
    settings: Settings,
    student: User,
    attempt_id: UUID,
) -> ActiveAttemptOut:
    attempt = await _owned_attempt_for_update(session, attempt_id, student.id)
    db_now = await _database_now(session)
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise ConflictError("This attempt is finalized. Use the result endpoint.")
    if db_now > _grace_deadline(attempt, settings):
        version = await _get_version(session, attempt)
        await _finalize_locked_attempt(
            session,
            attempt,
            version,
            db_now,
            expired=True,
        )
        await session.commit()
        await dispatch_attempt_notifications(session, settings, attempt.id)
        raise ConflictError("This attempt has expired. Use the result endpoint.")
    version = await _get_version(session, attempt)
    response = await _active_attempt_out(session, attempt, version, db_now, settings)
    await session.commit()
    return response


async def save_answer(
    session: AsyncSession,
    settings: Settings,
    student: User,
    attempt_id: UUID,
    payload: SaveAnswerRequest,
) -> None:
    attempt = await _owned_attempt_for_update(session, attempt_id, student.id)
    db_now = await _database_now(session)
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise ConflictError("Answers can only be changed during an active attempt.")
    if db_now >= attempt.expires_at:
        if db_now > _grace_deadline(attempt, settings):
            version = await _get_version(session, attempt)
            await _finalize_locked_attempt(
                session,
                attempt,
                version,
                db_now,
                expired=True,
            )
            await session.commit()
            await dispatch_attempt_notifications(session, settings, attempt.id)
        raise ConflictError("The answer deadline has passed.")

    version = await _get_version(session, attempt)
    questions = _question_index(version)
    question = questions.get(payload.question_id)
    if question is None:
        raise ValidationError("The question does not belong to this attempt.")
    if payload.selected_option_id is not None:
        options = _option_index(question)
        if payload.selected_option_id not in options:
            raise ValidationError("The selected option does not belong to this question.")

    answer = await session.scalar(
        select(AttemptAnswer).where(
            AttemptAnswer.attempt_id == attempt.id,
            AttemptAnswer.question_id == payload.question_id,
        )
    )
    if payload.selected_option_id is None:
        if answer is not None:
            await session.delete(answer)
    elif answer is None:
        session.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                question_id=payload.question_id,
                selected_option_id=payload.selected_option_id,
                answered_at=db_now,
            )
        )
    else:
        answer.selected_option_id = payload.selected_option_id
        answer.answered_at = db_now
    await session.commit()


async def submit_attempt(
    session: AsyncSession,
    settings: Settings,
    student: User,
    attempt_id: UUID,
) -> AttemptResultOut:
    attempt = await _owned_attempt_for_update(session, attempt_id, student.id)
    db_now = await _database_now(session)
    version = await _get_version(session, attempt)
    if attempt.status == AttemptStatus.IN_PROGRESS:
        await _finalize_locked_attempt(
            session,
            attempt,
            version,
            db_now,
            expired=db_now > _grace_deadline(attempt, settings),
        )
        await session.commit()
    await dispatch_attempt_notifications(session, settings, attempt.id)
    return await _result_out(session, attempt, version)


async def list_attempts(
    session: AsyncSession,
    student: User,
) -> list[AttemptSummaryOut]:
    rows = (
        await session.execute(
            select(Attempt, QuizVersion)
            .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
            .where(Attempt.user_id == student.id)
            .order_by(Attempt.started_at.desc(), Attempt.id)
        )
    ).all()
    return [_summary_out(attempt, version) for attempt, version in rows]


async def get_attempt_result(
    session: AsyncSession,
    user: User,
    attempt_id: UUID,
) -> AttemptResultOut:
    statement = select(Attempt).where(Attempt.id == attempt_id)
    if user.role != UserRole.ADMIN:
        statement = statement.where(Attempt.user_id == user.id)
    attempt = await session.scalar(statement)
    if attempt is None:
        raise NotFoundError("Attempt not found.")
    if attempt.status == AttemptStatus.IN_PROGRESS:
        raise ConflictError("The attempt is still in progress.")
    version = await _get_version(session, attempt)
    return await _result_out(session, attempt, version)


async def sweep_expired_attempts(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    batch_size: int = 100,
) -> int:
    async with session_factory() as session:
        attempts = (
            await session.scalars(
                select(Attempt)
                .where(
                    Attempt.status == AttemptStatus.IN_PROGRESS,
                    Attempt.expires_at + text("make_interval(secs => :grace_seconds)")
                    < func.clock_timestamp(),
                )
                .order_by(Attempt.expires_at, Attempt.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
                .params(grace_seconds=settings.submit_grace_seconds)
            )
        ).all()
        finalized = 0
        finalized_attempt_ids: list[UUID] = []
        for attempt in attempts:
            db_now = await _database_now(session)
            if db_now <= _grace_deadline(attempt, settings):
                continue
            version = await _get_version(session, attempt)
            await _finalize_locked_attempt(
                session,
                attempt,
                version,
                db_now,
                expired=True,
            )
            finalized += 1
            finalized_attempt_ids.append(attempt.id)
        await session.commit()
        for attempt_id in finalized_attempt_ids:
            await dispatch_attempt_notifications(session, settings, attempt_id)
        return finalized
