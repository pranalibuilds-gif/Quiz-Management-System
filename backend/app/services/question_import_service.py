import csv
import io
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.enums import Difficulty, QuizStatus
from app.models.quiz import Option, Question, Quiz
from app.schemas.question_import import ImportRowErrorOut, QuestionImportReportOut

REQUIRED_HEADERS = {
    "question_text",
    "marks",
    "difficulty",
    "option_a",
    "option_b",
    "correct_option",
}
OPTIONAL_HEADERS = {"explanation", "option_c", "option_d"}
ALLOWED_HEADERS = REQUIRED_HEADERS | OPTIONAL_HEADERS
OPTION_COLUMNS = ("option_a", "option_b", "option_c", "option_d")


@dataclass
class ParsedQuestion:
    question_text: str
    marks: int
    explanation: str | None
    difficulty: Difficulty
    options: list[tuple[str, bool]]


def _validate_headers(headers: list[Any]) -> list[str]:
    normalized = [str(header).strip() if header is not None else "" for header in headers]
    missing = sorted(REQUIRED_HEADERS - set(normalized))
    unknown = sorted(set(normalized) - ALLOWED_HEADERS)
    if missing:
        raise ValidationError(f"Missing required headers: {', '.join(missing)}.")
    if unknown:
        raise ValidationError(f"Unknown or extra headers: {', '.join(unknown)}.")
    if len(normalized) != len(set(normalized)):
        raise ValidationError("Header names must be unique.")
    return normalized


def _blank_row(row: dict[str, Any]) -> bool:
    return all(value is None or str(value).strip() == "" for value in row.values())


def parse_csv(data: bytes) -> tuple[list[str], list[tuple[int, dict[str, Any]]]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV file must be UTF-8 encoded.") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None:
        raise ValidationError("CSV file is missing headers.")
    headers = _validate_headers(reader.fieldnames)
    rows: list[tuple[int, dict[str, Any]]] = []
    for row_number, row in enumerate(reader, start=2):
        rows.append((row_number, {header: row.get(header) for header in headers}))
    return headers, rows


def parse_xlsx(data: bytes) -> tuple[list[str], list[tuple[int, dict[str, Any]]]]:
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValidationError("The uploaded .xlsx file is invalid.") from exc
    try:
        sheet = workbook.worksheets[0]
        header_row = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), ())
        headers = _validate_headers(list(header_row))
        rows: list[tuple[int, dict[str, Any]]] = []
        for row_number, values in enumerate(
            sheet.iter_rows(min_row=2, values_only=True), start=2
        ):
            values = list(values[: len(headers)])
            values.extend([None] * (len(headers) - len(values)))
            rows.append((row_number, dict(zip(headers, values, strict=True))))
        return headers, rows
    finally:
        workbook.close()


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def validate_row(row: dict[str, Any]) -> ParsedQuestion:
    question_text = _text(row.get("question_text"))
    if not question_text:
        raise ValueError("question_text is required.")

    marks_text = _text(row.get("marks"))
    try:
        marks = int(marks_text)
    except (TypeError, ValueError) as exc:
        raise ValueError("marks must be an integer >= 1.") from exc
    if marks < 1:
        raise ValueError("marks must be an integer >= 1.")

    difficulty_text = _text(row.get("difficulty")).upper()
    try:
        difficulty = Difficulty(difficulty_text)
    except ValueError as exc:
        raise ValueError("difficulty must be EASY, MEDIUM, or HARD.") from exc

    options: list[tuple[str, bool]] = []
    for column in OPTION_COLUMNS:
        option_text = _text(row.get(column))
        if option_text:
            options.append((option_text, False))
    if len(options) < 2:
        raise ValueError("At least 2 non-empty options are required.")

    correct = _text(row.get("correct_option"))
    if not correct:
        raise ValueError("correct_option is required.")
    option_by_letter = {
        column[-1].upper(): _text(row.get(column))
        for column in OPTION_COLUMNS
    }
    option_texts = [text for text, _ in options]
    if correct.upper() in option_by_letter:
        if correct.upper() in {"A", "B", "C", "D"} and option_by_letter[correct.upper()]:
            correct_text = option_by_letter[correct.upper()]
        else:
            raise ValueError("correct_option must point to a non-empty option.")
    elif correct in option_texts:
        correct_text = correct
    else:
        raise ValueError("correct_option must be a letter (A-D) or exact option text.")

    marked_first = False
    marked_options: list[tuple[str, bool]] = []
    for text, _ in options:
        is_correct = text == correct_text and not marked_first
        if is_correct:
            marked_first = True
        marked_options.append((text, is_correct))

    return ParsedQuestion(
        question_text=question_text,
        marks=marks,
        explanation=_text(row.get("explanation")) or None,
        difficulty=difficulty,
        options=marked_options,
    )


async def import_questions(
    session: AsyncSession,
    quiz_id: UUID,
    filename: str,
    data: bytes,
    max_file_bytes: int,
    max_rows: int,
) -> QuestionImportReportOut:
    if len(data) > max_file_bytes:
        raise ValidationError("Uploaded file exceeds the configured size limit.")

    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "csv":
        _, rows = parse_csv(data)
    elif suffix == "xlsx":
        _, rows = parse_xlsx(data)
    else:
        raise ValidationError("Only .csv and .xlsx files are supported.")

    nonblank_rows = [(number, row) for number, row in rows if not _blank_row(row)]
    if len(nonblank_rows) > max_rows:
        raise ValidationError("Uploaded file exceeds the configured row-count limit.")

    quiz = await session.scalar(select(Quiz).where(Quiz.id == quiz_id).with_for_update())
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    if quiz.status == QuizStatus.PUBLISHED:
        raise ConflictError("Unpublish the quiz before importing questions.")

    valid: list[ParsedQuestion] = []
    errors: list[ImportRowErrorOut] = []
    blank_count = len(rows) - len(nonblank_rows)
    for row_number, row in nonblank_rows:
        try:
            valid.append(validate_row(row))
        except ValueError as exc:
            errors.append(ImportRowErrorOut(row_number=row_number, error=str(exc)))

    if valid:
        last_order = await session.scalar(
            select(func.max(Question.order_index)).where(Question.quiz_id == quiz_id)
        )
        next_order = (last_order if last_order is not None else -1) + 1
        for parsed in valid:
            question = Question(
                quiz_id=quiz_id,
                question_text=parsed.question_text,
                marks=parsed.marks,
                explanation=parsed.explanation,
                difficulty=parsed.difficulty,
                order_index=next_order,
            )
            session.add(question)
            await session.flush()
            session.add_all(
                [
                    Option(
                        question_id=question.id,
                        option_text=text,
                        is_correct=is_correct,
                        order_index=index,
                    )
                    for index, (text, is_correct) in enumerate(parsed.options)
                ]
            )
            next_order += 1

    await session.commit()
    return QuestionImportReportOut(
        total_rows=len(nonblank_rows),
        imported_count=len(valid),
        skipped_count=len(errors),
        blank_rows_skipped=blank_count,
        errors=errors,
    )
