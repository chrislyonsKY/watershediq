"""Database module — async PostGIS session factory and SQLAlchemy models."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from watershediq.db.config import settings


class Base(DeclarativeBase):
    """SQLAlchemy declarative base for all ORM models."""

    pass


engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_size=10,
    max_overflow=20,
)

async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncSession:
    """FastAPI dependency — yields an async database session."""
    async with async_session() as session:
        yield session
