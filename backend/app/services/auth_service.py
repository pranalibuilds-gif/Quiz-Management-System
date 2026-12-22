import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    ValidationError,
)
from app.core.security import (
    create_access_token,
    create_password_reset_token,
    hash_password,
    hash_reset_token,
    verify_dummy_password,
    verify_password,
)
from app.models.enums import NotificationEventType, UserRole, UserStatus
from app.models.user import PasswordResetToken, User
from app.services.email_service import dispatch_notification

logger = logging.getLogger(__name__)


async def register_user(
    session: AsyncSession,
    name: str,
    email: str,
    password: str,
) -> User:
    password_hash = await run_in_threadpool(hash_password, password)
    try:
        async with session.begin():
            existing = await session.scalar(select(User.id).where(func.lower(User.email) == email))
            if existing is not None:
                raise ConflictError("An account with this email already exists.")
            user = User(
                name=name,
                email=email,
                password_hash=password_hash,
                role=UserRole.STUDENT,
                status=UserStatus.ACTIVE,
            )
            session.add(user)
            await session.flush()
        return user
    except IntegrityError as exc:
        if getattr(exc.orig, "constraint_name", None) == "uq_users_email_lower":
            raise ConflictError("An account with this email already exists.") from exc
        raise


async def login_user(
    session: AsyncSession,
    settings: Settings,
    email: str,
    password: str,
) -> tuple[User, str]:
    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        await run_in_threadpool(verify_dummy_password, password)
        raise AuthenticationError("Invalid email or password.")
    if not await run_in_threadpool(verify_password, password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")
    if user.status != UserStatus.ACTIVE:
        raise AuthorizationError("This account is inactive.")
    token, _ = create_access_token(settings, user.id, user.role, user.token_version)
    return user, token


async def revoke_user_tokens(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(
        update(User).where(User.id == user_id).values(token_version=User.token_version + 1)
    )
    await session.commit()


async def request_password_reset(
    session: AsyncSession,
    settings: Settings,
    email: str,
) -> None:
    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None:
        token = create_password_reset_token()
        now = datetime.now(UTC)
        session.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_reset_token(token),
                expires_at=now + timedelta(seconds=settings.reset_token_ttl_seconds),
            )
        )
        await session.commit()
        reset_link = f"http://localhost:5173/reset-password?token={token}"
        try:
            await dispatch_notification(
                session,
                settings,
                user,
                NotificationEventType.PASSWORD_RESET,
                "Reset your password",
                f"Use this link to reset your password: {reset_link}",
            )
        except Exception:
            logger.exception(
                "password_reset_notification_failed",
                extra={"user_id": str(user.id)},
            )
        if settings.environment == "development" and settings.email_backend == "console":
            logger.info(
                "password_reset_link",
                extra={
                    "email": user.email,
                    "reset_link": reset_link,
                },
            )


async def reset_password(
    session: AsyncSession,
    password_reset_token: str,
    new_password: str,
) -> None:
    new_hash = await run_in_threadpool(hash_password, new_password)
    digest = hash_reset_token(password_reset_token)

    async with session.begin():
        reset_id = await session.scalar(
            select(PasswordResetToken.id).where(PasswordResetToken.token_hash == digest)
        )
        if reset_id is None:
            raise ValidationError("Invalid or expired password reset token.")

        reset_owner = await session.scalar(
            select(PasswordResetToken.user_id).where(PasswordResetToken.id == reset_id)
        )
        if reset_owner is None:
            raise ValidationError("Invalid or expired password reset token.")

        await session.scalar(select(User.id).where(User.id == reset_owner).with_for_update())
        reset = await session.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.id == reset_id, PasswordResetToken.token_hash == digest)
            .with_for_update()
        )
        db_now = await session.scalar(select(func.clock_timestamp()))
        if reset is None or reset.used_at is not None or reset.expires_at <= db_now:
            raise ValidationError("Invalid or expired password reset token.")

        user = await session.scalar(select(User).where(User.id == reset_owner))
        if user is None:
            raise ValidationError("Invalid or expired password reset token.")
        await session.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=db_now)
        )
        user.password_hash = new_hash
        user.token_version += 1
        await session.flush()
