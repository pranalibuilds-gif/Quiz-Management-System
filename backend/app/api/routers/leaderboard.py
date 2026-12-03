from typing import Annotated, TypeAlias
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db_session
from app.models.user import User
from app.schemas.leaderboard import LeaderboardOut, LeaderboardScope
from app.services.leaderboard_service import get_leaderboard

router = APIRouter(prefix="/leaderboard", tags=["leaderboard"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040
ActiveUser: TypeAlias = Annotated[User, Depends(get_current_active_user)]  # noqa: UP040


@router.get("", response_model=LeaderboardOut)
async def get_scoped_leaderboard(
    session: DbSession,
    user: ActiveUser,
    scope: LeaderboardScope = LeaderboardScope.OVERALL,
    category_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> LeaderboardOut:
    return await get_leaderboard(
        session,
        scope,
        category_id=category_id,
        limit=limit,
        current_user_id=user.id,
    )
