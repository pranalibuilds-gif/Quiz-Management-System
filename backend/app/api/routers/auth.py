from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db_session
from app.core.rate_limit import enforce_auth_rate_limit
from app.models.user import User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from app.schemas.user import UserMeResponse
from app.services.auth_service import (
    login_user,
    register_user,
    request_password_reset,
    reset_password,
    revoke_user_tokens,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
DbSession: TypeAlias = Annotated[AsyncSession, Depends(get_db_session)]  # noqa: UP040


@router.post(
    "/register",
    response_model=UserMeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def register(payload: RegisterRequest, session: DbSession) -> User:
    return await register_user(
        session,
        payload.name,
        str(payload.email),
        payload.password,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def login(
    payload: LoginRequest,
    request: Request,
    session: DbSession,
) -> TokenResponse:
    _, token = await login_user(
        session,
        request.app.state.settings,
        str(payload.email),
        payload.password,
    )
    return TokenResponse(
        access_token=token,
        expires_in=request.app.state.settings.access_token_ttl_seconds,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    user: Annotated[User, Depends(get_current_active_user)],
    session: DbSession,
) -> Response:
    await revoke_user_tokens(session, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserMeResponse)
async def me(user: Annotated[User, Depends(get_current_active_user)]) -> User:
    return user


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    session: DbSession,
) -> MessageResponse:
    await request_password_reset(
        session,
        request.app.state.settings,
        str(payload.email),
    )
    return MessageResponse(
        message="If the account exists, password reset instructions will be sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password_endpoint(
    payload: ResetPasswordRequest,
    session: DbSession,
) -> MessageResponse:
    await reset_password(session, payload.token, payload.new_password)
    return MessageResponse(message="Password has been reset.")
