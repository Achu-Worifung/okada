"""Async SQLAlchemy engine, session factory and FastAPI session dependency."""
from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base shared by every ORM model.

    Importing models registers them on ``Base.metadata`` which Alembic uses for
    autogeneration.
    """


_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    echo=False,
    pool_pre_ping=True,
    future=True,
)

SessionFactory = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
)


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the session factory (overridable in tests / for ad-hoc sessions)."""
    return SessionFactory


async def get_session() -> AsyncIterator[AsyncSession]:
    """Yield a transactional session; commit on success, rollback on error.

    Used as a FastAPI dependency so request handlers never manage transactions
    manually.
    """
    async with SessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
