from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_settings

SessionMaker = async_sessionmaker[AsyncSession]


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    return create_async_engine(settings.database_url, echo=settings.sql_echo, pool_pre_ping=True)


@lru_cache
def _sessionmaker() -> SessionMaker:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


def get_sessionmaker() -> SessionMaker:
    """Dependency for code that must own its session lifetime, such as a stream."""
    return _sessionmaker()


async def get_session(
    sessionmaker: SessionMaker = Depends(get_sessionmaker),
) -> AsyncIterator[AsyncSession]:
    """Dependency for ordinary request-scoped endpoints."""
    async with sessionmaker() as session:
        yield session
