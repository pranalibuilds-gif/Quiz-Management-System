from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.enums import Difficulty, QuizStatus
from app.schemas.question import QuestionAdminOut, QuestionStudentOut

ThumbnailUrl = Annotated[AnyHttpUrl, Field(max_length=2048)]


class QuizCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    category_id: UUID
    difficulty: Difficulty
    duration_minutes: int = Field(gt=0)
    passing_percentage: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    negative_mark_penalty: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=5, decimal_places=2
    )
    max_attempts: int = Field(ge=1)
    thumbnail_url: ThumbnailUrl | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_schedule_to_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Schedule timestamps must include a UTC offset.")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def validate_schedule(self) -> "QuizCreate":
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("The quiz end time must be after its start time.")
        return self


class QuizUpdate(QuizCreate):
    pass


class QuizStatusUpdate(BaseModel):
    status: QuizStatus


class QuizAdminOut(BaseModel):
    id: UUID
    title: str
    description: str | None
    category_id: UUID
    category_name: str
    difficulty: Difficulty
    duration_minutes: int
    passing_percentage: Decimal
    negative_mark_penalty: Decimal
    max_attempts: int
    thumbnail_url: str | None
    status: QuizStatus
    starts_at: datetime | None
    ends_at: datetime | None
    current_version_id: UUID | None
    question_count: int
    total_marks: int
    questions: list[QuestionAdminOut]


class QuizStudentListOut(BaseModel):
    id: UUID
    title: str
    description: str | None
    category_id: UUID
    category_name: str
    difficulty: Difficulty
    duration_minutes: int
    passing_percentage: Decimal
    negative_mark_penalty: Decimal
    max_attempts: int
    thumbnail_url: str | None
    question_count: int
    total_marks: int
    popularity: int
    created_at: datetime


class QuizStudentDetailOut(QuizStudentListOut):
    starts_at: datetime | None
    ends_at: datetime | None
    attempts_used: int
    attempts_remaining: int
    has_active_attempt: bool
    active_attempt_id: UUID | None
    questions: list[QuestionStudentOut]
