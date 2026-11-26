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

DEMO_TEST_TITLE = "Основы радиосвязи"
ENTRY_TEST_TITLE = "РМ № 1: входной контроль"
# Так тест назывался до миграции 0019, которая сделала его допуском к РМ № 1.
OLD_ENTRY_TEST_TITLE = "СКРРСС: входной контроль"
RM2_TEST_TITLE = "РМ № 2: входной контроль"
RM3_TEST_TITLE = "РМ № 3: входной контроль"
# Тесты «проверка знаний» по РМ № 1–3 (0030): с 0033 по 0038 были допусками к своим РМ, теперь в
# архиве, как и прежние допуски «входной контроль».
KNOWLEDGE_TEST_TITLES = [
    "РМ № 1. Точка-точка: проверка знаний",
    "РМ № 2. Точка-многоточка: проверка знаний",
    "РМ № 3. Звезда: проверка знаний",
]
# Входное тестирование по РМ № 1–3 (0038) — допуски к своим РМ.
ADMISSION_TEST_TITLES = [
    "РМ № 1. Точка-точка: входное тестирование",
    "РМ № 2. Точка-многоточка: входное тестирование",
    "РМ № 3. Звезда: входное тестирование",
]
HEAD_TEST_TITLES = sorted(
    [
        ENTRY_TEST_TITLE,
        RM2_TEST_TITLE,
        RM3_TEST_TITLE,
        *KNOWLEDGE_TEST_TITLES,
        *ADMISSION_TEST_TITLES,
    ]
)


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
    # Один преподаватель — администратор 2026 (0018, 0020; демо-аккаунт удалён); группы 332 и
    # 333 (0018) вместо демо; демо-тест (0007), допуски к РМ № 1 (0017), № 2 (0019) и № 3 (0026)
    # три теста «проверка знаний» по РМ № 1–3 (0030) и три входных тестирования (0038);
    # обучающиеся группы 332 (0033, 0034).
    assert await _counts(app) == (1, 2, 18 + 19, 10)
    async with app.state.sessionmaker() as db:
        # Демо-тест не модемный, значит относится к СКРС (бэкфилл миграции 0008).
        demo = await db.scalar(select(QuizTest).where(QuizTest.title == DEMO_TEST_TITLE))
        assert demo is not None and demo.discipline == "skrs"

    status = await client.get("/api/auth/status")
    assert status.json() == {"setup_required": False}
    async with app.state.sessionmaker() as db:
        assert sorted(await db.scalars(select(Group.name))) == ["332", "333"]
        assert list(await db.scalars(select(Teacher.login))) == ["Vdovin"]
        teacher = await db.scalar(select(Teacher).where(Teacher.login == "Vdovin"))
        assert teacher is not None and teacher.is_admin
        assert teacher.full_name == "Вдовин Александр Владимирович"
        roster = await db.scalars(
            select(Student).join(Group).where(Group.name == "333").order_by(Student.last_name)
        )
        names = [student.full_name for student in roster]
        assert len(names) == 18 and names[0] == "Ахмяров Самат Рифатович"
        assert "Алексеев Дмитрий Сергеевич" not in names
        # ФИО поправлены миграцией 0021.
        assert "Шестаков Климентий Андреевич" in names
        assert "Шестаков Кирилл Алексеевич" not in names

    await _migrate(database_url, "downgrade", "0006")
    assert await _counts(app) == (0, 0, 0, 0)

    # Уже существующие записи (тут — группа 333 без студентов) миграция не дублирует.
    async with app.state.sessionmaker() as db:
        db.add(Group(name="333"))
        await db.commit()
    await _migrate(database_url, "upgrade", "head")
    assert await _counts(app) == (1, 2, 18 + 19, 10)


async def test_real_groups_migration_keeps_added_students(app: FastAPI, database_url: str) -> None:
    await _migrate(database_url, "downgrade", "0006")
    await _migrate(database_url, "upgrade", "0017")
    # Обучающиеся, добавленные вручную, не теряются: демо-группа 334 с ними остаётся как есть.
    async with app.state.sessionmaker() as db:
        demo_334 = await db.scalar(select(Group).where(Group.name == "334"))
        group_333 = await db.scalar(select(Group).where(Group.name == "333"))
        assert demo_334 is not None and group_333 is not None
        db.add(Student(group_id=demo_334.id, last_name="Новый", first_name="Иван", code="1111"))
        db.add(Student(group_id=group_333.id, last_name="Свой", first_name="Иван", code="1112"))
        await db.commit()
    await _migrate(database_url, "upgrade", "head")
    async with app.state.sessionmaker() as db:
        assert sorted(await db.scalars(select(Group.name))) == ["332", "333", "334"]
        count_333 = await db.scalar(
            select(func.count()).select_from(Student).join(Group).where(Group.name == "333")
        )
        assert count_333 == 18 + 1
    assert await _counts(app) == (1, 3, 19 + 9 + 19, 10)
    # Откат возвращает демо-аккаунт, убирает профиль 2026 и пустую группу 332;
    # повторный подъём ничего не дублирует.
    await _migrate(database_url, "downgrade", "0017")
    assert await _counts(app) == (1, 2, 19 + 9, 2)
    await _migrate(database_url, "upgrade", "head")
    assert await _counts(app) == (1, 3, 19 + 9 + 19, 10)


async def test_skrrss_entry_test_migration(app: FastAPI, database_url: str) -> None:
    await _migrate(database_url, "downgrade", "0016")
    await _migrate(database_url, "upgrade", "head")
    assert await _test_titles(app) == HEAD_TEST_TITLES

    async with app.state.sessionmaker() as db:
        rm2 = await db.scalar(select(QuizTest).where(QuizTest.title == RM2_TEST_TITLE))
        assert rm2 is not None
        # Прежний допуск в архиве (0033): допуск к РМ № 2 теперь входное тестирование (0038).
        assert (rm2.lab_key, rm2.status, rm2.discipline) == (None, "archived", "skrrss")
        admissions = dict(
            (
                await db.execute(
                    select(QuizTest.lab_key, QuizTest.title).where(QuizTest.lab_key.is_not(None))
                )
            ).all()
        )
        assert admissions == dict(
            zip(("r448tn-c-band", "rm2", "rm3"), ADMISSION_TEST_TITLES, strict=True)
        )
        test = await db.scalar(
            select(QuizTest)
            .where(QuizTest.title == ENTRY_TEST_TITLE)
            .options(selectinload(QuizTest.questions).selectinload(Question.options))
        )
        assert test is not None
        assert (test.discipline, test.status) == ("skrrss", "archived")
        assert test.lab_key is None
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
        group = Group(name="entry-test-group")
        db.add(group)
        await db.flush()
        db.add(QuizSession(test_id=test.id, group_id=group.id, starts_at=datetime.now(UTC)))
        await db.commit()

    await _migrate(database_url, "downgrade", "0016")
    assert await _test_titles(app) == [OLD_ENTRY_TEST_TITLE]
    await _migrate(database_url, "upgrade", "head")
    assert await _test_titles(app) == HEAD_TEST_TITLES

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
