import argparse
import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import create_database_engine, create_session_factory
from app.models.attempt import Attempt, AttemptAnswer
from app.models.category import Category
from app.models.enums import AttemptStatus, Difficulty, QuizStatus, UserRole, UserStatus
from app.models.quiz import Option, Question, Quiz, QuizVersion
from app.models.user import User
from app.services.quiz_service import publish_quiz

_SEED_LOCK_NAME = "quiz-management-demo-seed"
_STUDENTS = (
    ("Demo Student One", "student1@demo-quiz.example.com"),
    ("Demo Student Two", "student2@demo-quiz.example.com"),
    ("Demo Student Three", "student3@demo-quiz.example.com"),
)


@dataclass(frozen=True)
class QuestionSpec:
    text: str
    explanation: str
    options: tuple[str, str, str]
    correct_option_index: int


@dataclass(frozen=True)
class QuizSpec:
    title: str
    category_name: str
    difficulty: Difficulty
    duration_minutes: int
    passing_percentage: Decimal
    questions: tuple[QuestionSpec, ...]
    published: bool = True


@dataclass(frozen=True)
class DemoSeedSummary:
    categories_created: int
    students_created: int
    quizzes_created: int
    questions_created: int
    attempts_created: int


_QUIZZES = (
    QuizSpec(
        title="Demo: Python Foundations",
        category_name="Python",
        difficulty=Difficulty.EASY,
        duration_minutes=15,
        passing_percentage=Decimal("70.00"),
        questions=(
            QuestionSpec(
                "Which keyword defines a function in Python?",
                "The def keyword introduces a function definition.",
                ("func", "def", "function"),
                1,
            ),
            QuestionSpec(
                "Which value represents an empty list?",
                "Square brackets create an empty list.",
                ("{}", "()", "[]"),
                2,
            ),
            QuestionSpec(
                "Which built-in function returns the number of items?",
                "len returns the number of items in a collection.",
                ("size", "len", "count"),
                1,
            ),
        ),
    ),
    QuizSpec(
        title="Demo: PostgreSQL Essentials",
        category_name="PostgreSQL",
        difficulty=Difficulty.MEDIUM,
        duration_minutes=20,
        passing_percentage=Decimal("70.00"),
        questions=(
            QuestionSpec(
                "Which clause filters rows before grouping?",
                "WHERE filters source rows before GROUP BY is applied.",
                ("HAVING", "WHERE", "ORDER BY"),
                1,
            ),
            QuestionSpec(
                "Which type stores timezone-aware timestamps?",
                "TIMESTAMPTZ stores an absolute timestamp with timezone conversion.",
                ("DATE", "TIMESTAMP", "TIMESTAMPTZ"),
                2,
            ),
            QuestionSpec(
                "Which command creates a new database?",
                "CREATE DATABASE creates a database in PostgreSQL.",
                ("CREATE DATABASE", "NEW DATABASE", "ADD DATABASE"),
                0,
            ),
        ),
    ),
    QuizSpec(
        title="Demo: Web Security Basics",
        category_name="Web Security",
        difficulty=Difficulty.MEDIUM,
        duration_minutes=15,
        passing_percentage=Decimal("70.00"),
        questions=(
            QuestionSpec(
                "Which practice prevents SQL injection?",
                "Parameterized queries keep SQL structure separate from user values.",
                ("Parameterized queries", "String concatenation", "HTML escaping"),
                0,
            ),
            QuestionSpec(
                "Which header helps prevent MIME sniffing?",
                "X-Content-Type-Options: nosniff disables MIME sniffing.",
                ("X-Frame-Options", "X-Content-Type-Options", "ETag"),
                1,
            ),
            QuestionSpec(
                "Where should a password be stored?",
                "Passwords should be stored as a slow, salted password hash.",
                ("Plain text", "Reversible encryption", "Argon2 hash"),
                2,
            ),
        ),
    ),
    QuizSpec(
        title="Demo: Advanced Python (Draft)",
        category_name="Python",
        difficulty=Difficulty.HARD,
        duration_minutes=25,
        passing_percentage=Decimal("75.00"),
        published=False,
        questions=(
            QuestionSpec(
                "What does a context manager provide?",
                "A context manager manages setup and cleanup around a block.",
                ("Resource lifecycle management", "Static typing", "Database indexing"),
                0,
            ),
            QuestionSpec(
                "Which protocol method is used by async iterators?",
                "__anext__ advances an asynchronous iterator.",
                ("__next__", "__anext__", "__iter__"),
                1,
            ),
        ),
    ),
)


def _student_password(password: str | None, settings: Settings) -> str:
    if password is None and settings.demo_student_password is not None:
        password = settings.demo_student_password.get_secret_value()
    if password is None:
        raise ValueError("Set DEMO_STUDENT_PASSWORD or pass --student-password to seed demo users.")
    if len(password) < 12:
        raise ValueError("The demo student password must contain at least 12 characters.")
    return password


async def _get_or_create_category(
    session: AsyncSession,
    name: str,
) -> tuple[Category, bool]:
    category = await session.scalar(
        select(Category).where(func.lower(Category.name) == name.lower())
    )
    if category is not None:
        return category, False
    category = Category(name=name, description=f"Demo assessment category for {name}.")
    session.add(category)
    await session.flush()
    return category, True


async def _get_or_create_student(
    session: AsyncSession,
    name: str,
    email: str,
    password_hash: str | None,
) -> tuple[User, bool]:
    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None:
        if user.role != UserRole.STUDENT or user.status != UserStatus.ACTIVE:
            raise ValueError(f"Existing demo account {email} must be an active student.")
        return user, False
    if password_hash is None:
        raise RuntimeError("A password hash is required to create a demo student.")
    user = User(
        name=name,
        email=email,
        password_hash=password_hash,
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    await session.flush()
    return user, True


async def _add_quiz_content(
    session: AsyncSession,
    quiz: Quiz,
    spec: QuizSpec,
) -> int:
    for question_index, question_spec in enumerate(spec.questions):
        question = Question(
            quiz_id=quiz.id,
            question_text=question_spec.text,
            marks=5,
            explanation=question_spec.explanation,
            difficulty=spec.difficulty,
            order_index=question_index + 1,
        )
        session.add(question)
        await session.flush()
        session.add_all(
            [
                Option(
                    question_id=question.id,
                    option_text=option_text,
                    is_correct=option_index == question_spec.correct_option_index,
                    order_index=option_index + 1,
                )
                for option_index, option_text in enumerate(question_spec.options)
            ]
        )
    await session.flush()
    return len(spec.questions)


async def _get_or_create_quiz(
    session: AsyncSession,
    category: Category,
    spec: QuizSpec,
) -> tuple[Quiz, QuizVersion | None, bool, int]:
    quiz = await session.scalar(select(Quiz).where(Quiz.title == spec.title))
    if quiz is not None:
        expected_status = QuizStatus.PUBLISHED if spec.published else QuizStatus.DRAFT
        if quiz.status != expected_status:
            raise ValueError(f"Existing demo quiz {spec.title!r} has an unexpected status.")
        version = (
            await session.scalar(
                select(QuizVersion).where(
                    QuizVersion.id == quiz.current_version_id,
                    QuizVersion.quiz_id == quiz.id,
                )
            )
            if quiz.current_version_id is not None
            else None
        )
        if spec.published and version is None:
            raise ValueError(f"Published demo quiz {spec.title!r} has no current version.")
        return quiz, version, False, 0

    quiz = Quiz(
        title=spec.title,
        description=f"Sample quiz for the {spec.category_name} demo category.",
        category_id=category.id,
        difficulty=spec.difficulty,
        duration_minutes=spec.duration_minutes,
        passing_percentage=spec.passing_percentage,
        max_attempts=3,
        status=QuizStatus.DRAFT,
    )
    session.add(quiz)
    await session.flush()
    question_count = await _add_quiz_content(session, quiz, spec)
    version = None
    if spec.published:
        await publish_quiz(session, quiz, category.name)
        quiz.status = QuizStatus.PUBLISHED
        await session.flush()
        version = await session.scalar(
            select(QuizVersion).where(
                QuizVersion.id == quiz.current_version_id,
                QuizVersion.quiz_id == quiz.id,
            )
        )
        if version is None:
            raise RuntimeError(f"Failed to create a snapshot for {spec.title!r}.")
    return quiz, version, True, question_count


async def _seed_attempts(
    session: AsyncSession,
    students: list[User],
    published_quizzes: list[tuple[Quiz, QuizVersion]],
    settings: Settings,
) -> int:
    created = 0
    seed_now = datetime.now(UTC).replace(microsecond=0)
    for student_index, student in enumerate(students):
        for quiz_index, (quiz, version) in enumerate(published_quizzes):
            existing = await session.scalar(
                select(Attempt.id)
                .where(
                    Attempt.user_id == student.id,
                    Attempt.quiz_id == quiz.id,
                    Attempt.quiz_version_id == version.id,
                )
                .limit(1)
            )
            if existing is not None:
                continue

            questions = version.questions_snapshot["questions"]
            total_marks = sum(question["marks"] for question in questions)
            correct_count = (student_index + quiz_index) % len(questions) + 1
            incorrect_count = int(correct_count < len(questions))
            unanswered_count = len(questions) - correct_count - incorrect_count
            score = sum(question["marks"] for question in questions[:correct_count])
            percentage = (Decimal(score * 100) / Decimal(total_marks)).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
            weekly_demo_attempt = student_index == 0 and quiz_index == 0
            status = (
                AttemptStatus.COMPLETED
                if weekly_demo_attempt or (student_index + quiz_index) % 2 != 0
                else AttemptStatus.EXPIRED
            )
            started_at = (
                seed_now - timedelta(minutes=10)
                if weekly_demo_attempt
                else seed_now
                - timedelta(
                    days=1 + student_index * 3 + quiz_index * 2,
                    hours=student_index,
                )
            )
            expires_at = started_at + timedelta(minutes=version.duration_minutes)
            if weekly_demo_attempt:
                completed_at = seed_now - timedelta(minutes=2)
            elif status == AttemptStatus.EXPIRED:
                completed_at = expires_at
            else:
                completed_at = expires_at - timedelta(minutes=5)
            finalized_at = completed_at + timedelta(
                seconds=(
                    settings.submit_grace_seconds + 1 if status == AttemptStatus.EXPIRED else 2
                )
            )
            question_order = [question["id"] for question in questions]
            option_orders = {
                question["id"]: [option["id"] for option in question["options"]]
                for question in questions
            }
            attempt = Attempt(
                quiz_id=quiz.id,
                quiz_version_id=version.id,
                user_id=student.id,
                status=status,
                question_order=question_order,
                option_orders=option_orders,
                score=score,
                total_marks=total_marks,
                percentage=percentage,
                correct_count=correct_count,
                incorrect_count=incorrect_count,
                unanswered_count=unanswered_count,
                started_at=started_at,
                expires_at=expires_at,
                completed_at=completed_at,
                finalized_at=finalized_at,
            )
            session.add(attempt)
            await session.flush()
            answered_at = min(completed_at, expires_at) - timedelta(seconds=1)
            for question_index, question in enumerate(questions):
                if question_index < correct_count:
                    selected_option = next(
                        option for option in question["options"] if option["is_correct"]
                    )
                elif question_index < correct_count + incorrect_count:
                    selected_option = next(
                        option for option in question["options"] if not option["is_correct"]
                    )
                else:
                    continue
                session.add(
                    AttemptAnswer(
                        attempt_id=attempt.id,
                        question_id=UUID(question["id"]),
                        selected_option_id=UUID(selected_option["id"]),
                        answered_at=answered_at,
                    )
                )
            created += 1
    await session.flush()
    return created


async def seed_demo_data(
    session: AsyncSession,
    student_password: str | None = None,
) -> DemoSeedSummary:
    settings = get_settings()
    resolved_password = _student_password(student_password, settings)
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_name, 0))"),
        {"lock_name": _SEED_LOCK_NAME},
    )

    categories: dict[str, Category] = {}
    categories_created = 0
    for spec in _QUIZZES:
        category, created = await _get_or_create_category(session, spec.category_name)
        categories[spec.category_name] = category
        categories_created += int(created)

    password_hash = None
    students: list[User] = []
    students_created = 0
    for name, email in _STUDENTS:
        existing = await session.scalar(select(User.id).where(func.lower(User.email) == email))
        if existing is None and password_hash is None:
            password_hash = await run_in_threadpool(hash_password, resolved_password)
        student, created = await _get_or_create_student(
            session,
            name,
            email,
            password_hash,
        )
        students.append(student)
        students_created += int(created)

    published_quizzes: list[tuple[Quiz, QuizVersion]] = []
    quizzes_created = 0
    questions_created = 0
    for spec in _QUIZZES:
        quiz, version, created, question_count = await _get_or_create_quiz(
            session,
            categories[spec.category_name],
            spec,
        )
        quizzes_created += int(created)
        questions_created += question_count
        if spec.published:
            if version is None:
                raise RuntimeError(f"Published demo quiz {spec.title!r} has no version.")
            published_quizzes.append((quiz, version))

    attempts_created = await _seed_attempts(
        session,
        students,
        published_quizzes,
        settings,
    )
    await session.commit()
    return DemoSeedSummary(
        categories_created=categories_created,
        students_created=students_created,
        quizzes_created=quizzes_created,
        questions_created=questions_created,
        attempts_created=attempts_created,
    )


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed reproducible demo quiz data.")
    parser.add_argument("--student-password")
    args = parser.parse_args()
    settings = get_settings()
    if args.student_password is None and settings.demo_student_password is not None:
        args.student_password = settings.demo_student_password.get_secret_value()
    if args.student_password is None:
        parser.error("Set DEMO_STUDENT_PASSWORD or pass --student-password.")
    if len(args.student_password) < 12:
        parser.error("Demo student password must contain at least 12 characters.")
    return args


async def _run_seed(student_password: str) -> DemoSeedSummary:
    settings = get_settings()
    engine = create_database_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            return await seed_demo_data(session, student_password)
    finally:
        await engine.dispose()


def main() -> None:
    args = _arguments()
    summary = asyncio.run(_run_seed(args.student_password))
    print(
        "Demo seed complete: "
        f"{summary.categories_created} categories, "
        f"{summary.students_created} students, "
        f"{summary.quizzes_created} quizzes, "
        f"{summary.questions_created} questions, "
        f"{summary.attempts_created} attempts created."
    )
    print(
        "Demo student accounts: student1@demo-quiz.example.com, "
        "student2@demo-quiz.example.com, student3@demo-quiz.example.com"
    )
    print("Use DEMO_STUDENT_PASSWORD to log in.")


if __name__ == "__main__":
    main()
