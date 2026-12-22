from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, field_serializer

from app.models.enums import AttemptStatus, Difficulty


class ActiveAttemptOptionOut(BaseModel):
    id: UUID
    option_text: str


class ActiveAttemptQuestionOut(BaseModel):
    id: UUID
    question_text: str
    marks: int
    difficulty: Difficulty
    selected_option_id: UUID | None
    options: list[ActiveAttemptOptionOut]


class ActiveAttemptOut(BaseModel):
    attempt_id: UUID
    quiz_id: UUID
    quiz_version_id: UUID
    title: str
    status: AttemptStatus
    started_at: datetime
    expires_at: datetime
    server_now: datetime
    remaining_seconds: int
    is_submittable: bool
    questions: list[ActiveAttemptQuestionOut]


class SaveAnswerRequest(BaseModel):
    question_id: UUID
    selected_option_id: UUID | None


class AttemptSummaryOut(BaseModel):
    attempt_id: UUID
    quiz_id: UUID
    quiz_version_id: UUID
    title: str
    status: AttemptStatus
    score: Decimal | None
    total_marks: int
    percentage: Decimal | None
    passed: bool | None
    correct_count: int | None
    incorrect_count: int | None
    unanswered_count: int | None
    time_taken_seconds: int | None
    started_at: datetime
    completed_at: datetime | None
    finalized_at: datetime | None

    @field_serializer("score", when_used="json")
    def serialize_score(self, value: Decimal | None) -> int | float | None:
        if value is None:
            return None
        if value == value.to_integral_value():
            return int(value)
        return float(value)


class AttemptResultOptionOut(BaseModel):
    id: UUID
    option_text: str
    is_correct: bool


class AttemptResultQuestionOut(BaseModel):
    id: UUID
    question_text: str
    marks: int
    selected_option_id: UUID | None
    correct_option_id: UUID
    is_correct: bool
    explanation: str | None
    options: list[AttemptResultOptionOut]


class AttemptResultOut(AttemptSummaryOut):
    certificate_id: UUID | None = None
    certificate_verification_code: str | None = None
    certificate_status: str | None = None
    questions: list[AttemptResultQuestionOut]
