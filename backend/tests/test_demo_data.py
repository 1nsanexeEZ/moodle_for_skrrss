import asyncio

from alembic import command
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select, text

from heimdall_server.migrate import alembic_config
from heimdall_server.models import Base, Group, Student, Teacher

DEMO_CREDENTIALS = {"login": "demo", "password": "demo-pass-123"}


async def _migrate(database_url: str, action: str, revision: str) -> None:
    config = alembic_config(database_url)
    await asyncio.to_thread(getattr(command, action), config, revision)


async def _counts(app: FastAPI) -> tuple[int, int, int, int]:
    async with app.state.sessionmaker() as db:
        return (
            await db.scalar(select(func.count()).select_from(Teacher)),
            await db.scalar(select(func.count()).select_from(Group)),
            await db.scalar(select(func.count()).select_from(Student)),
            await db.scalar(select(func.count()).select_from(Base.metadata.tables["tests"])),
        )


async def test_demo_data_migration_seeds_once_and_rolls_back(
    client: AsyncClient, app: FastAPI, database_url: str
) -> None:
    await _migrate(database_url, "downgrade", "0006")
    await _migrate(database_url, "upgrade", "head")
    assert await _counts(app) == (1, 2, 22, 1)
    async with app.state.sessionmaker() as db:
        # Демо-тест не модемный, значит относится к СКРС (бэкфилл миграции 0008).
        assert await db.scalar(text("SELECT discipline FROM tests")) == "skrs"

    login = await client.post("/api/auth/login", json=DEMO_CREDENTIALS)
    assert login.status_code == 200, login.text
    groups = await client.get("/api/groups")
    assert sorted(group["name"] for group in groups.json()) == ["333", "334"]

    await _migrate(database_url, "downgrade", "0006")
    assert await _counts(app) == (0, 0, 0, 0)

    # Уже существующие записи (тут — группа 333 без студентов) миграция не дублирует.
    async with app.state.sessionmaker() as db:
        db.add(Group(name="333"))
        await db.commit()
    await _migrate(database_url, "upgrade", "head")
    assert await _counts(app) == (1, 2, 8, 1)
