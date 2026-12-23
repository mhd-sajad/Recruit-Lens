"""Database engine and asynchronous session management."""

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from alembic.config import Config
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alembic import command
from app.config import settings
from app.db.base import Base


def get_database_url() -> str:
    """Format database URL with proper absolute paths for SQLite if needed."""
    url = settings.DATABASE_URL
    if url.startswith("sqlite+aiosqlite:///"):
        rel_path = url.replace("sqlite+aiosqlite:///", "")
        if not Path(rel_path).is_absolute():
            abs_path = (settings.PROJECT_ROOT / rel_path).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite+aiosqlite:///{abs_path}"
    return url


# Create asynchronous engine
engine = create_async_engine(
    get_database_url(),
    echo=settings.DEBUG,
    future=True,
    # SQLite pool pre-ping
    pool_pre_ping=True,
)


if engine.dialect.name == "sqlite":

    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(connection: Any, _record: Any) -> None:
        """SQLite ignores foreign keys, and leaves deleted text in the file, unless told not to."""
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA secure_delete=ON")
        cursor.close()


# Create sessionmaker
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency yielding an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Create the tables directly (tests only; the app uses migrate_db)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def migrate_db() -> None:
    """Bring the database to the current version, creating it if needed."""
    # Built here, not read from alembic.ini, because that file would replace the app's logging.
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[2] / "alembic"))
    # In a thread, because alembic/env.py starts its own event loop.
    await asyncio.to_thread(command.upgrade, config, "head")
