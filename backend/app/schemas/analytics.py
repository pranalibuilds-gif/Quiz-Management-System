from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, field_serializer

from app.models.enums import AttemptStatus


class StudentRecentAttemptOut(BaseModel):
    attempt_id: UUID
    quiz_id: UUID
    quiz_version_id: UUID
    title: str
    category_id: UUID
    category_name: str
    status: AttemptStatus
    score: Decimal
    total_marks: int
    percentage: Decimal
    passed: bool
    finalized_at: datetime

    @field_serializer("score", when_used="json")
    def serialize_score(self, value: Decimal) -> int | float:
        if value == value.to_integral_value():
            return int(value)
        return float(value)


class StudentDashboardOut(BaseModel):
    total_finalized_attempts: int
    distinct_quizzes_attempted: int
    passed_count: int
    failed_count: int
    average_score: Decimal | None
    highest_score: Decimal | None
    total_questions_answered: int
    recent_attempts: list[StudentRecentAttemptOut]


class AttemptsOverTimeOut(BaseModel):
    day: date
    attempts_count: int
    average_score: Decimal | None


class RegistrationsOverTimeOut(BaseModel):
    day: date
    registrations_count: int


class AverageQuizScoreOut(BaseModel):
    quiz_id: UUID
    title: str
    attempts_count: int
    average_score: Decimal | None


class PassFailRatioOut(BaseModel):
    passed_count: int
    failed_count: int


class PopularQuizOut(BaseModel):
    quiz_id: UUID
    title: str
    attempts_count: int


class PopularCategoryOut(BaseModel):
    category_id: UUID
    category_name: str
    attempts_count: int


class AdminDashboardOut(BaseModel):
    total_students: int
    total_quizzes: int
    published_quizzes: int
    draft_quizzes: int
    unpublished_quizzes: int
    total_questions: int
    total_attempts: int
    average_score: Decimal | None
    passed_attempts: int
    failed_attempts: int
    attempts_over_time: list[AttemptsOverTimeOut]
    registrations_over_time: list[RegistrationsOverTimeOut]
    average_quiz_scores: list[AverageQuizScoreOut]
    pass_fail_ratio: PassFailRatioOut
    most_popular_quizzes: list[PopularQuizOut]
    most_popular_categories: list[PopularCategoryOut]


class AdminAttemptListItemOut(BaseModel):
    attempt_id: UUID
    user_id: UUID
    user_name: str
    user_email: str
    quiz_id: UUID
    quiz_version_id: UUID
    title: str
    status: AttemptStatus
    score: Decimal | None
    total_marks: int
    percentage: Decimal | None
    passed: bool | None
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


class AdminAttemptListOut(BaseModel):
    items: list[AdminAttemptListItemOut]
    total: int
    page: int
    page_size: int
