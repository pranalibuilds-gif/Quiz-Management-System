from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    jwt_secret_key: SecretStr = Field(min_length=32)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    rate_limit_enabled: bool = True
    auth_rate_limit_per_minute: int = Field(default=10, gt=0)
    access_token_ttl_seconds: int = Field(default=900, gt=0)
    submit_grace_seconds: int = Field(default=5, ge=0)
    sweeper_interval_seconds: int = Field(default=30, gt=0)
    enable_sweeper: bool = True
    reset_token_ttl_seconds: int = Field(default=900, gt=0)
    import_max_file_bytes: int = Field(default=2 * 1024 * 1024, gt=0)
    import_max_rows: int = Field(default=500, gt=0)
    email_backend: Literal["console", "smtp"] = "console"
    email_from: str = "noreply@example.com"
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, gt=0, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_use_tls: bool = True
    environment: str = "development"
    admin_name: str | None = None
    admin_email: str | None = None
    admin_password: SecretStr | None = None
    demo_student_password: SecretStr | None = Field(default=None, min_length=12)

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        normalized = [origin.strip().rstrip("/") for origin in origins]
        for origin in normalized:
            try:
                parsed = urlsplit(origin)
                _ = parsed.port
            except ValueError as exc:
                raise ValueError("CORS origins must be explicit HTTP or HTTPS origins.") from exc
            if (
                "*" in parsed.netloc
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.hostname is None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
                or any(character.isspace() for character in origin)
            ):
                raise ValueError("CORS origins must be explicit HTTP or HTTPS origins.")
        return normalized


@lru_cache
def get_settings() -> Settings:
    return Settings()
