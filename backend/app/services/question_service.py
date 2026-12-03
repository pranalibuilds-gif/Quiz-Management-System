from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.enums import QuizStatus
from app.models.quiz import Option, Question, Quiz
from app.schemas.question import (
    OptionAdminOut,
    QuestionAdminOut,
    QuestionCreate,
    QuestionUpdate,
)


async def load_question_rows(
    session: AsyncSession,
    quiz_id: UUID,
) -> list[tuple[Question, list[Option]]]:
    questions = (
        await session.scalars(
            select(Question)
            .where(Question.quiz_id == quiz_id)
            .order_by(Question.order_index, Question.id)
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
    options_by_question: dict[UUID, list[Option]] = {}
    for option in options:
        options_by_question.setdefault(option.question_id, []).append(option)
    return [(question, options_by_question.get(question.id, [])) for question in questions]


def question_admin_out(question: Question, options: list[Option]) -> QuestionAdminOut:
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


async def list_quiz_questions(
    session: AsyncSession,
    quiz_id: UUID,
) -> list[QuestionAdminOut]:
    quiz_exists = await session.scalar(select(Quiz.id).where(Quiz.id == quiz_id))
    if quiz_exists is None:
        raise NotFoundError("Quiz not found.")
    rows = await load_question_rows(session, quiz_id)
    return [question_admin_out(question, options) for question, options in rows]


async def create_question(
    session: AsyncSession,
    quiz_id: UUID,
    payload: QuestionCreate,
) -> QuestionAdminOut:
    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update())
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    if quiz.status == QuizStatus.PUBLISHED:
        raise ConflictError("Unpublish the quiz before modifying questions.")

    last_order = await session.scalar(
        select(func.max(Question.order_index)).where(Question.quiz_id == quiz_id)
    )
    question = Question(
        quiz_id=quiz_id,
        question_text=payload.question_text,
        marks=payload.marks,
        explanation=payload.explanation,
        difficulty=payload.difficulty,
        order_index=(last_order if last_order is not None else -1) + 1,
    )
    session.add(question)
    await session.flush()
    session.add_all(
        [
            Option(
                question_id=question.id,
                option_text=option.option_text,
                is_correct=option.is_correct,
                order_index=index,
            )
            for index, option in enumerate(payload.options)
        ]
    )
    await session.commit()
    rows = await load_question_rows(session, quiz_id)
    created = next(question_row for question_row, _ in rows if question_row.id == question.id)
    options = next(options for question_row, options in rows if question_row.id == question.id)
    return question_admin_out(created, options)


async def update_question(
    session: AsyncSession,
    question_id: UUID,
    payload: QuestionUpdate,
) -> QuestionAdminOut:
    quiz_id = await session.scalar(select(Question.quiz_id).where(Question.id == question_id))
    if quiz_id is None:
        raise NotFoundError("Question not found.")
    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update())
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    if quiz.status == QuizStatus.PUBLISHED:
        raise ConflictError("Unpublish the quiz before modifying questions.")
    question = await session.scalar(
        select(Question).where(Question.id == question_id).with_for_update()
    )
    if question is None:
        raise NotFoundError("Question not found.")

    for field in ("question_text", "marks", "explanation", "difficulty"):
        if field in payload.model_fields_set:
            setattr(question, field, getattr(payload, field))

    if payload.options is not None:
        current_options = list(
            await session.scalars(select(Option).where(Option.question_id == question_id))
        )
        current_ids = {option.id for option in current_options}
        requested_ids = {option.id for option in payload.options if option.id is not None}
        if not requested_ids.issubset(current_ids):
            raise ValidationError("Options must belong to this question.")
        for option in current_options:
            await session.delete(option)
        await session.flush()
        session.add_all(
            [
                Option(
                    id=option.id,
                    question_id=question_id,
                    option_text=option.option_text,
                    is_correct=option.is_correct,
                    order_index=index,
                )
                for index, option in enumerate(payload.options)
            ]
        )

    await session.commit()
    rows = await load_question_rows(session, quiz_id)
    updated = next(question_row for question_row, _ in rows if question_row.id == question_id)
    options = next(options for question_row, options in rows if question_row.id == question_id)
    return question_admin_out(updated, options)


async def delete_question(session: AsyncSession, question_id: UUID) -> None:
    quiz_id = await session.scalar(select(Question.quiz_id).where(Question.id == question_id))
    if quiz_id is None:
        raise NotFoundError("Question not found.")
    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update())
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    if quiz.status == QuizStatus.PUBLISHED:
        raise ConflictError("Unpublish the quiz before modifying questions.")
    question = await session.scalar(
        select(Question).where(Question.id == question_id).with_for_update()
    )
    if question is None:
        raise NotFoundError("Question not found.")
    await session.delete(question)
    await session.commit()
