import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

from app.core.config import Settings
from app.models.enums import UserRole

JWT_ALGORITHM = "HS256"


@lru_cache(maxsize=1)
def _password_hasher() -> PasswordHash:
    return PasswordHash.recommended()


_DUMMY_PASSWORD_HASH = _password_hasher().hash("constant-time-dummy-password")


def hash_password(password: str) -> str:
    return _password_hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher().verify(password, password_hash)
    except (HashVerificationError, UnknownHashError):
        return False


def verify_dummy_password(password: str) -> None:
    verify_password(password, _DUMMY_PASSWORD_HASH)


def create_access_token(
    settings: Settings,
    user_id: UUID,
    role: UserRole,
    token_version: int,
    *,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(seconds=settings.access_token_ttl_seconds)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "role": role.value,
            "ver": token_version,
            "iat": issued_at,
            "exp": expires_at,
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )
    return token, expires_at


def decode_access_token(settings: Settings, token: str) -> dict[str, object]:
    claims = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "role", "ver", "iat", "exp"]},
    )
    UUID(claims["sub"])
    UserRole(claims["role"])
    if type(claims["ver"]) is not int or claims["ver"] < 1:
        raise jwt.InvalidTokenError("Invalid token version.")
    return claims


def create_password_reset_token() -> str:
    return secrets.token_urlsafe(32)


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
