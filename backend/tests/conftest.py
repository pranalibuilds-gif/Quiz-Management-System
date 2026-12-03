import os
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

_TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
os.environ.setdefault(
    "DATABASE_URL",
    _TEST_DATABASE_URL or "postgresql+asyncpg://test:test@127.0.0.1:5432/test",
)
os.environ.setdefault("JWT_SECRET_KEY", "pytest-jwt-secret-that-is-long-enough-for-tests")

from app.core.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest_asyncio.fixture
async def database_engine() -> AsyncIterator[AsyncEngine]:
    if not _TEST_DATABASE_URL:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests.")

    schema = f"test_{uuid4().hex}"
    admin_engine = create_async_engine(_TEST_DATABASE_URL)
    test_engine = create_async_engine(
        _TEST_DATABASE_URL,
        connect_args={"server_settings": {"search_path": schema}},
    )
    try:
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        async with test_engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        yield test_engine
    finally:
        async with test_engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        await test_engine.dispose()
        await admin_engine.dispose()


@pytest_asyncio.fixture
async def app(database_engine: AsyncEngine):
    settings = Settings(
        _env_file=None,
        database_url=_TEST_DATABASE_URL or "postgresql+asyncpg://test:test@127.0.0.1/test",
        jwt_secret_key=SecretStr("pytest-jwt-secret-that-is-long-enough-for-tests"),
        access_token_ttl_seconds=900,
        reset_token_ttl_seconds=900,
        environment="development",
        enable_sweeper=False,
        rate_limit_enabled=False,
    )
    application = create_app(settings)
    await application.state.db_engine.dispose()
    application.state.db_engine = database_engine
    application.state.session_factory = async_sessionmaker(
        database_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return application


@pytest_asyncio.fixture
async def db_session(app) -> AsyncIterator[AsyncSession]:
    async with app.state.session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as test_client:
        yield test_client
