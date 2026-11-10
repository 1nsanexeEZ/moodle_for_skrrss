"""Тест-допуск РМ № 3 из миграции 0026.

Перед каждым тестом база очищается, поэтому проверяем сами структуры модуля миграции, а запись в
базу — вызовом её функций.
"""

import importlib
from datetime import UTC, datetime

from fastapi import FastAPI
from sqlalchemy import func, select

from heimdall_server.models import Question, QuestionOption
from heimdall_server.models import Test as QuizTest
from heimdall_server.models import TestSession as QuizSession
from heimdall_server.schemas.tests import QuestionIn
from tests.test_labs import _make_group

migration = importlib.import_module("heimdall_server.migrations.versions.0026_rm3_admission_test")
QUESTIONS = migration.RM3_QUESTIONS
three_questions = importlib.import_module(
    "heimdall_server.migrations.versions.0027_rm3_admission_three_questions"
)


def test_questions_are_well_formed() -> None:
    assert len(QUESTIONS) == 15
    assert len({question["text"] for question in QUESTIONS}) == len(QUESTIONS)
    for question in QUESTIONS:
        options = question["options"]
        assert 3 <= len(options) <= 4, question["text"]
        assert sum(is_correct for _, is_correct in options) == 1, question["text"]
        assert len({text for text, _ in options}) == len(options), question["text"]
        # Те же правила, что у вопроса, созданного через API.
        QuestionIn(
            type="single",
            text=question["text"],
            options=[{"text": text, "is_correct": correct} for text, correct in options],
        )


def test_correct_option_does_not_stand_out() -> None:
    positions = set()
    for question in QUESTIONS:
        options = question["options"]
        correct = next(text for text, is_correct in options if is_correct)
        positions.add(next(i for i, (_, is_correct) in enumerate(options) if is_correct))
        longest_wrong = max(len(text) for text, is_correct in options if not is_correct)
        assert len(correct) <= longest_wrong * 1.1, question["text"]
    assert positions == {0, 1, 2, 3}


async def _rm3_counts(app: FastAPI) -> tuple[int, int]:
    async with app.state.sessionmaker() as db:
        tests = await db.scalar(
            select(func.count()).select_from(QuizTest).where(QuizTest.lab_key == "rm3")
        )
        questions = await db.scalar(select(func.count()).select_from(Question))
    return tests or 0, questions or 0


async def test_seed_is_published_like_rm1(app: FastAPI) -> None:
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._seed_rm3)
        await conn.run_sync(migration._seed_rm3)  # повторный запуск тест не дублирует

    assert await _rm3_counts(app) == (1, 15)
    async with app.state.sessionmaker() as db:
        test = await db.scalar(select(QuizTest).where(QuizTest.lab_key == "rm3"))
    assert test is not None
    assert test.title == "РМ № 3: входной контроль"
    assert test.status == "published"
    assert test.discipline == "skrrss"
    assert test.time_limit_sec == 300
    assert test.questions_per_attempt is None
    assert test.shuffle_questions is True
    assert test.shuffle_options is True
    assert test.show_result_to_student is True
    assert test.pass_thresholds == {"5": 90, "4": 75, "3": 60}


async def test_only_three_basic_questions_remain(app: FastAPI) -> None:
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._seed_rm3)
        await conn.run_sync(three_questions._keep_three_questions)
        await conn.run_sync(three_questions._keep_three_questions)  # второй запуск ничего не меняет

    assert await _rm3_counts(app) == (1, 3)
    async with app.state.sessionmaker() as db:
        rows = (await db.execute(select(Question.position, Question.text))).all()
        options = await db.scalar(select(func.count()).select_from(QuestionOption))
    assert sorted(rows) == list(enumerate(three_questions.KEPT_QUESTIONS))
    assert options == 12


async def test_launched_test_keeps_its_questions(app: FastAPI) -> None:
    group_id, _ = await _make_group(app)
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._seed_rm3)
    async with app.state.sessionmaker() as db:
        test_id = await db.scalar(select(QuizTest.id).where(QuizTest.lab_key == "rm3"))
        db.add(QuizSession(test_id=test_id, group_id=group_id, starts_at=datetime.now(UTC)))
        await db.commit()

    async with app.state.engine.begin() as conn:
        await conn.run_sync(three_questions._keep_three_questions)
    assert await _rm3_counts(app) == (1, 15)


async def test_downgrade_keeps_launched_test(app: FastAPI) -> None:
    group_id, _ = await _make_group(app)
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._seed_rm3)
    async with app.state.sessionmaker() as db:
        test_id = await db.scalar(select(QuizTest.id).where(QuizTest.lab_key == "rm3"))
        session = QuizSession(test_id=test_id, group_id=group_id, starts_at=datetime.now(UTC))
        db.add(session)
        await db.commit()
        session_id = session.id

    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._remove_rm3)
    assert await _rm3_counts(app) == (1, 15)

    async with app.state.sessionmaker() as db:
        await db.delete(await db.get(QuizSession, session_id))
        await db.commit()
    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._remove_rm3)
    assert await _rm3_counts(app) == (0, 0)
