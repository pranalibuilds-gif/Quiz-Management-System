from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import UserStatus


class UserMeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    role: str
    status: str
    created_at: datetime


class UpdateUserStatusRequest(BaseModel):
    status: UserStatus


class AdminUserListItemOut(BaseModel):
    id: UUID
    name: str
    email: str
    status: UserStatus
    created_at: datetime
    quizzes_attempted: int
    average_score: Decimal | None
    highest_score: Decimal | None


class AdminUserListOut(BaseModel):
    items: list[AdminUserListItemOut]
    total: int
    limit: int
    offset: int


class AdminAttemptHistoryItemOut(BaseModel):
    attempt_id: UUID
    quiz_id: UUID
    quiz_title: str
    status: str
    score: int | None
    percentage: Decimal | None
    completed_at: datetime | None
    finalized_at: datetime | None


class AdminUserDetailOut(AdminUserListItemOut):
    attempts: list[AdminAttemptHistoryItemOut] = Field(default_factory=list)
