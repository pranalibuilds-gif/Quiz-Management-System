from typing import Annotated, TypeAlias
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_access_token
from app.db.session import get_db_session
from app.models.enums import UserRole, UserStatus
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


async def get_current_active_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: DbSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    if credentials is None:
        raise AuthenticationError("Authentication is required.")
    try:
        claims = decode_access_token(settings, credentials.credentials)
        user_id = UUID(str(claims["sub"]))
        token_role = UserRole(str(claims["role"]))
        token_version = claims["ver"]
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError) as exc:
        raise AuthenticationError("Invalid or expired access token.") from exc

    user = await session.scalar(select(User).where(User.id == user_id))
    if (
        user is None
        or user.status != UserStatus.ACTIVE
        or user.token_version != token_version
        or user.role != token_role
    ):
        raise AuthenticationError("Invalid or expired access token.")
    return user


async def require_admin(
    user: Annotated[User, Depends(get_current_active_user)],
) -> User:
    if user.role != UserRole.ADMIN:
        raise AuthorizationError("Administrator access is required.")
    return user


async def require_student(
    user: Annotated[User, Depends(get_current_active_user)],
) -> User:
    if user.role != UserRole.STUDENT:
        raise AuthorizationError("Student access is required.")
    return user
