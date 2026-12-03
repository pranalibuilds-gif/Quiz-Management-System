import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.services.attempt_service import sweep_expired_attempts

logger = logging.getLogger(__name__)


async def run_attempt_sweeper(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    while True:
        try:
            await sweep_expired_attempts(session_factory, settings)
        except SQLAlchemyError:
            logger.exception("Attempt expiration sweep failed; it will retry.")
        await asyncio.sleep(settings.sweeper_interval_seconds)
