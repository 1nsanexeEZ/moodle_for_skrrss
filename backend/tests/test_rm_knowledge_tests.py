"""Тесты «проверка знаний» по РМ № 1–3 из миграции 0030 (с 0038 — в архиве, не допуски).

Перед каждым тестом база очищается, поэтому проверяем сами структуры модуля миграции, а запись в
базу — вызовом её функций.
"""

import importlib
import re
from datetime import UTC, datetime

from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from heimdall_server.models import Question, QuestionOption
from heimdall_server.models import Test as QuizTest
from heimdall_server.models import TestSession as QuizSession
from heimdall_server.schemas.tests import QuestionIn
from tests.test_demo_data import _migrate
from tests.test_labs import _make_group

migration = importlib.import_module("heimdall_server.migrations.versions.0030_rm_knowledge_tests")
TESTS = migration.KNOWLEDGE_TESTS
ALL_QUESTIONS = [question for test in TESTS for question in test["questions"]]


def test_questions_are_well_formed() -> None:
    assert [test["title"] for test in TESTS] == [
        "РМ № 1. Точка-точка: проверка знаний",
        "РМ № 2. Точка-многоточка: проверка знаний",
        "РМ № 3. Звезда: проверка знаний",
    ]
    assert len({question["text"] for question in ALL_QUESTIONS}) == len(ALL_QUESTIONS)
    for test in TESTS:
        assert len(test["questions"]) == 5, test["title"]
        # Хотя бы один вопрос с несколькими верными ответами на каждое РМ.
        assert any(q["type"] == "multiple" for q in test["questions"]), test["title"]
    for question in ALL_QUESTIONS:
        options = question["options"]
        correct = sum(is_correct for _, is_correct in options)
        assert 3 <= len(options) <= 5, question["text"]
        assert len({text for text, _ in options}) == len(options), question["text"]
        if question["type"] == "single":
            assert correct == 1, question["text"]
        else:
            assert question["type"] == "multiple"
            assert 2 <= correct < len(options), question["text"]
            assert "Отметьте все верные варианты" in question["text"]
        # Те же правила, что у вопроса, созданного через API.
        QuestionIn(
            type=question["type"],
            text=question["text"],
            options=[{"text": text, "is_correct": correct} for text, correct in options],
        )


def test_no_frequency_plan_values() -> None:
    """Частоты, адреса и SVLAN плана меняются: вопросы проверяют понимание, а не числа."""
    for question in ALL_QUESTIONS:
        for text in [question["text"], *(option for option, _ in question["options"])]:
            assert not re.search(r"\d{4,}|\d+\.\d+\.\d+|\d \d{3}", text), text


def test_correct_option_does_not_stand_out() -> None:
    positions = set()
    for question in ALL_QUESTIONS:
        if question["type"] != "single":
            continue
        options = question["options"]
        correct = next(text for text, is_correct in options if is_correct)
        positions.add(next(i for i, (_, is_correct) in enumerate(options) if is_correct))
        longest_wrong = max(len(text) for text, is_correct in options if not is_correct)
        assert len(correct) <= longest_wrong * 1.1, question["text"]
    assert positions == {0, 1, 2, 3}


async def _counts(app: FastAPI) -> tuple[int, int, int]:
    """Тесты «проверка знаний», их вопросы и варианты: тесты других миграций не считаются."""
    own = QuizTest.title.in_(migration.TITLES)
    async with app.state.sessionmaker() as db:
        tests = await db.scalar(select(func.count()).select_from(QuizTest).where(own))
        questions = await db.scalar(
            select(func.count()).select_from(Question).join(QuizTest).where(own)
        )
        options = await db.scalar(
            select(func.count())
            .select_from(QuestionOption)
            .join(Question)
            .join(QuizTest)
            .where(own)
        )
    return tests or 0, questions or 0, options or 0


EXPECTED_OPTIONS = sum(len(question["options"]) for question in ALL_QUESTIONS)


async def test_seed_is_published_and_not_admission(app: FastAPI) -> None:
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._seed)
        await conn.run_sync(migration._seed)  # повторный запуск тесты не дублирует

    assert await _counts(app) == (3, 15, EXPECTED_OPTIONS)
    async with app.state.sessionmaker() as db:
        rows = list(
            await db.scalars(
                select(QuizTest)
                .order_by(QuizTest.id)
                .options(selectinload(QuizTest.questions).selectinload(Question.options))
            )
        )
    assert [test.title for test in rows] == list(migration.TITLES)
    for test, source in zip(rows, TESTS, strict=True):
        assert test.status == "published"
        assert test.discipline == "skrrss"
        assert test.lab_key is None
        assert test.questions_per_attempt is None
        assert test.shuffle_questions and test.shuffle_options and test.show_result_to_student
        assert test.pass_thresholds == {"5": 90, "4": 75, "3": 60}
        assert [(q.position, q.type, q.text, q.points) for q in test.questions] == [
            (i, q["type"], q["text"], 1) for i, q in enumerate(source["questions"])
        ]
        for question, expected in zip(test.questions, source["questions"], strict=True):
            assert [(o.text, o.is_correct) for o in question.options] == expected["options"]


async def test_seed_skips_existing_title(app: FastAPI) -> None:
    async with app.state.sessionmaker() as db:
        db.add(QuizTest(title=migration.RM2_TEST["title"], status="draft", discipline="skrrss"))
        await db.commit()
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._seed)
    assert await _counts(app) == (
        3,
        10,
        sum(
            len(q["options"])
            for t in (migration.RM1_TEST, migration.RM3_TEST)
            for q in t["questions"]
        ),
    )


async def test_downgrade_removes_only_own_unlaunched_tests(app: FastAPI) -> None:
    group_id, _ = await _make_group(app)
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._seed)
    async with app.state.sessionmaker() as db:
        # Чужой тест и тест-допуск откат не трогает.
        db.add(QuizTest(title="Свой тест преподавателя", discipline="skrrss"))
        db.add(QuizTest(title=migration.RM3_TEST["title"], discipline="skrrss", lab_key="rm3"))
        rm1_id = await db.scalar(
            select(QuizTest.id).where(QuizTest.title == migration.RM1_TEST["title"])
        )
        session = QuizSession(test_id=rm1_id, group_id=group_id, starts_at=datetime.now(UTC))
        db.add(session)
        await db.commit()
        session_id = session.id

    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._remove)
    async with app.state.sessionmaker() as db:
        titles = sorted(await db.scalars(select(QuizTest.title)))
        questions = await db.scalar(select(func.count()).select_from(Question))
    # Запущенный тест РМ № 1 остался вместе с вопросами.
    assert titles == sorted(
        [migration.RM1_TEST["title"], migration.RM3_TEST["title"], "Свой тест преподавателя"]
    )
    assert questions == 5

    async with app.state.sessionmaker() as db:
        await db.delete(await db.get(QuizSession, session_id))
        await db.commit()
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._remove)
    async with app.state.sessionmaker() as db:
        titles = sorted(await db.scalars(select(QuizTest.title)))
    assert titles == sorted([migration.RM3_TEST["title"], "Свой тест преподавателя"])
    assert await _counts(app) == (1, 0, 0)


async def test_migration_downgrade_and_upgrade(app: FastAPI, database_url: str) -> None:
    """Настоящий откат 0030 и повторный подъём: свои тесты уходят и возвращаются, чужие остаются."""
    async with app.state.sessionmaker() as db:
        db.add(QuizTest(title="Свой тест преподавателя", discipline="skrrss"))
        await db.commit()
    # База уже на head, а данные миграций очищены: откат проходит и без своих тестов.
    await _migrate(database_url, "downgrade", "0029")
    await _migrate(database_url, "upgrade", "head")
    assert await _counts(app) == (3, 15, EXPECTED_OPTIONS)

    await _migrate(database_url, "downgrade", "0029")
    async with app.state.sessionmaker() as db:
        titles = list(await db.scalars(select(QuizTest.title)))
    assert titles == ["Свой тест преподавателя"]
    assert await _counts(app) == (0, 0, 0)

    await _migrate(database_url, "upgrade", "head")
    assert await _counts(app) == (3, 15, EXPECTED_OPTIONS)
