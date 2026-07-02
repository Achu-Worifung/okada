"""Async SQLAlchemy engine, session factory and FastAPI session dependency."""
from __future__ import annotations

from collections.abc import AsyncIterator
from enum import StrEnum

from sqlalchemy import Enum as SAEnum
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


def str_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """A SQLAlchemy enum type that stores the members' *values* (e.g. ``sender``).

    Plain ``SAEnum(Enum)`` persists member *names* (``SENDER``), which does not
    match the lowercase values the migrations create the Postgres types with.
    """
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda cls: [member.value for member in cls],
    )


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
