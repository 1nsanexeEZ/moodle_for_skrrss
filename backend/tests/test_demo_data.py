import asyncio
from datetime import UTC, datetime

from alembic import command
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from heimdall_server.migrate import alembic_config
from heimdall_server.models import Base, Group, Question, Student, Teacher

# Под алиасами, чтобы pytest не принимал модели Test* за классы с тестами.
from heimdall_server.models import Test as QuizTest
from heimdall_server.models import TestSession as QuizSession

DEMO_CREDENTIALS = {"login": "demo", "password": "demo-pass-123"}
DEMO_TEST_TITLE = "Основы радиосвязи"
ENTRY_TEST_TITLE = "СКРРСС: входной контроль"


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


async def _test_titles(app: FastAPI) -> list[str]:
    async with app.state.sessionmaker() as db:
        return sorted(await db.scalars(select(QuizTest.title)))


async def test_demo_data_migration_seeds_once_and_rolls_back(
    client: AsyncClient, app: FastAPI, database_url: str
) -> None:
    await _migrate(database_url, "downgrade", "0006")
    await _migrate(database_url, "upgrade", "head")
    # Демо-тест (0007) и входной тест СКРРСС (0017).
    assert await _counts(app) == (1, 2, 22, 2)
    async with app.state.sessionmaker() as db:
        # Демо-тест не модемный, значит относится к СКРС (бэкфилл миграции 0008).
        demo = await db.scalar(select(QuizTest).where(QuizTest.title == DEMO_TEST_TITLE))
        assert demo is not None and demo.discipline == "skrs"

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
    assert await _counts(app) == (1, 2, 8, 2)


async def test_skrrss_entry_test_migration(app: FastAPI, database_url: str) -> None:
    await _migrate(database_url, "downgrade", "0016")
    await _migrate(database_url, "upgrade", "head")
    assert await _test_titles(app) == [ENTRY_TEST_TITLE]

    async with app.state.sessionmaker() as db:
        test = await db.scalar(
            select(QuizTest)
            .where(QuizTest.title == ENTRY_TEST_TITLE)
            .options(selectinload(QuizTest.questions).selectinload(Question.options))
        )
        assert test is not None
        assert (test.discipline, test.status) == ("skrrss", "published")
        assert (test.time_limit_sec, test.questions_per_attempt) == (300, None)
        assert test.shuffle_questions and test.shuffle_options and test.show_result_to_student
        assert test.pass_thresholds == {"5": 90, "4": 75, "3": 60}
        assert [(q.type, q.points) for q in test.questions] == [
            ("single", 1),
            ("number", 1),
            ("single", 1),
        ]
        capital, fingers, president = test.questions
        assert [o.text for o in capital.options if o.is_correct] == ["Москва"]
        assert len(capital.options) == 4
        assert (fingers.number_value, fingers.tolerance, fingers.tolerance_mode) == (5, 0, "abs")
        assert fingers.options == []
        assert [o.text for o in president.options if o.is_correct] == [
            "Путин Владимир Владимирович"
        ]
        assert len(president.options) == 4

        # Тест уже запускали для группы — откат его не удаляет, повторный подъём не дублирует.
        group = Group(name="333")
        db.add(group)
        await db.flush()
        db.add(QuizSession(test_id=test.id, group_id=group.id, starts_at=datetime.now(UTC)))
        await db.commit()

    await _migrate(database_url, "downgrade", "0016")
    assert await _test_titles(app) == [ENTRY_TEST_TITLE]
    await _migrate(database_url, "upgrade", "head")
    assert await _test_titles(app) == [ENTRY_TEST_TITLE]

    # Не запущенный тест откат удаляет вместе с вопросами.
    async with app.state.sessionmaker() as db:
        await db.execute(delete(QuizSession))
        await db.commit()
    await _migrate(database_url, "downgrade", "0016")
    assert await _test_titles(app) == []
    async with app.state.sessionmaker() as db:
        assert (
            await db.scalar(select(func.count()).select_from(Base.metadata.tables["questions"]))
            == 0
        )
    await _migrate(database_url, "upgrade", "head")
