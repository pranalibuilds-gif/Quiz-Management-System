from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.enums import AttemptStatus
from app.schemas.attempt import AttemptSummaryOut
from app.schemas.quiz import QuizCreate
from app.services.attempt_service import _calculate_score


def test_negative_marking_example() -> None:
    score, percentage = _calculate_score(
        correct_marks=30,
        incorrect_count=2,
        penalty=Decimal("2.50"),
        total_marks=60,
    )

    assert score == Decimal("25.00")
    assert percentage == Decimal("41.67")


def test_negative_marking_floor() -> None:
    score, percentage = _calculate_score(
        correct_marks=0,
        incorrect_count=3,
        penalty=Decimal("2.50"),
        total_marks=40,
    )

    assert score == Decimal("0.00")
    assert percentage == Decimal("0.00")


def test_negative_penalty_validation() -> None:
    with pytest.raises(ValidationError):
        QuizCreate(
            title="Negative marking",
            category_id="00000000-0000-0000-0000-000000000001",
            difficulty="EASY",
            duration_minutes=10,
            passing_percentage=Decimal("50.00"),
            negative_mark_penalty=Decimal("-0.01"),
            max_attempts=1,
        )


def test_decimal_attempt_scores_serialize_as_json_numbers() -> None:
    now = datetime.now(UTC)
    output = AttemptSummaryOut(
        attempt_id=uuid4(),
        quiz_id=uuid4(),
        quiz_version_id=uuid4(),
        title="Score",
        status=AttemptStatus.COMPLETED,
        score=Decimal("5.25"),
        total_marks=10,
        percentage=Decimal("52.50"),
        passed=False,
        correct_count=1,
        incorrect_count=1,
        unanswered_count=0,
        time_taken_seconds=2,
        started_at=now,
        completed_at=now,
        finalized_at=now,
    )

    assert output.model_dump(mode="json")["score"] == 5.25
