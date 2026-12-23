"""The account command, and starting the app on an older database."""

import importlib.util
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.db.base import Base
from app.db.session import engine, migrate_db

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("create_user", ROOT / "scripts" / "create_user.py")
assert spec and spec.loader
create_user = importlib.util.module_from_spec(spec)
spec.loader.exec_module(create_user)


async def sign_in(client: AsyncClient, password: str) -> int:
    res = await client.post(
        "/api/v1/auth/login", json={"email": "boss@example.com", "password": password}
    )
    return res.status_code


async def test_first_admin_and_password_reset(async_client: AsyncClient) -> None:
    first, second = "FirstPass123!", "SecondPass123!"
    await create_user.save_user("Boss@Example.com", first, "Boss", "admin", reset=False)
    assert await sign_in(async_client, first) == 200

    with pytest.raises(ValueError, match="already exists"):
        await create_user.save_user("boss@example.com", second, "", "admin", reset=False)
    with pytest.raises(ValueError, match="at least 8"):
        await create_user.save_user("boss@example.com", "weak", "", "admin", reset=True)

    await create_user.save_user("boss@example.com", second, "", "admin", reset=True)
    assert await sign_in(async_client, first) == 401
    assert await sign_in(async_client, second) == 200


async def test_migrations_build_the_same_tables_as_the_models() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await migrate_db()
    with closing(sqlite3.connect(str(engine.url.database))) as conn:
        for table in Base.metadata.sorted_tables:
            found = {r[1] for r in conn.execute(f'PRAGMA table_info("{table.name}")')}
            assert found == {c.name for c in table.columns}, table.name
        conn.execute("DROP TABLE alembic_version")
