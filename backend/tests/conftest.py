"""Pytest fixtures for backend test suite."""

import os
import tempfile
from collections.abc import AsyncGenerator, Awaitable, Callable

# clean_db drops every table, so point the app at throwaway data before it is imported.
_tmp = tempfile.TemporaryDirectory(prefix="recruit-lens-tests-")
os.environ["ENV_FILE"] = ""
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp.name}/test.db"
os.environ["DATA_DIR_NAME"] = _tmp.name
os.environ["LLM_PROVIDER"] = "off"

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.worker.runner import claim_next  # noqa: E402
from app.worker.tasks import process_batch_ingestion  # noqa: E402


@pytest.fixture(autouse=True)
async def clean_db() -> AsyncGenerator[None]:
    """Ensure database schema is fresh and clean for each test function."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest.fixture
def run_queue() -> Callable[[], Awaitable[None]]:
    """Does the waiting background work now."""

    async def run() -> None:
        while task_id := await claim_next():
            await process_batch_ingestion(task_id)

    return run


@pytest.fixture
async def async_client() -> AsyncGenerator[AsyncClient]:
    """Provide an asynchronous HTTP test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
