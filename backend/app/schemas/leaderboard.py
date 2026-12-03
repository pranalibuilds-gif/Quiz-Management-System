from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel


class LeaderboardScope(StrEnum):
    OVERALL = "OVERALL"
    CATEGORY = "CATEGORY"
    MONTHLY = "MONTHLY"
    WEEKLY = "WEEKLY"


class LeaderboardEntryOut(BaseModel):
    rank: int
    user_id: UUID
    user_name: str
    average_score: Decimal
    quizzes_completed: int
    latest_best_finalized_at: datetime


class LeaderboardOut(BaseModel):
    scope: LeaderboardScope
    category_id: UUID | None
    window_start_utc: datetime | None
    window_end_utc: datetime | None
    entries: list[LeaderboardEntryOut]
    current_user_entry: LeaderboardEntryOut | None
