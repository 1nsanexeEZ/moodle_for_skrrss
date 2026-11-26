"""Входное тестирование по РМ № 1–3 из миграции 0038 — допуски к своим РМ.

Перед каждым тестом база очищается, поэтому проверяем сами структуры модуля миграции, а запись в
базу — вызовом её функций.
"""

import importlib
from datetime import UTC, datetime

from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from heimdall_server.models import PracticeLesson, Question
from heimdall_server.models import Test as QuizTest
from heimdall_server.models import TestSession as QuizSession
from heimdall_server.schemas.tests import QuestionIn
from tests.test_demo_data import _migrate
from tests.test_labs import _make_group

migration = importlib.import_module("heimdall_server.migrations.versions.0038_rm_entry_tests")
knowledge = importlib.import_module("heimdall_server.migrations.versions.0030_rm_knowledge_tests")
TESTS = migration.ENTRY_TESTS
ALL_QUESTIONS = [question for test in TESTS for question in test["questions"]]
LAB_KEYS = ("r448tn-c-band", "rm2", "rm3")


def _correct(test: dict, number: int) -> list[str]:
    return [text for text, ok in test["questions"][number - 1]["options"] if ok]


def test_questions_match_the_document() -> None:
    assert [test["title"] for test in TESTS] == [
        "РМ № 1. Точка-точка: входное тестирование",
        "РМ № 2. Точка-многоточка: входное тестирование",
        "РМ № 3. Звезда: входное тестирование",
    ]
    assert len({question["text"] for question in ALL_QUESTIONS}) == len(ALL_QUESTIONS)
    for test in TESTS:
        assert len(test["questions"]) == 5, test["title"]
    for question in ALL_QUESTIONS:
        options = question["options"]
        assert len({text for text, _ in options}) == len(options), question["text"]
        assert ("Отметьте все верные варианты" in question["text"]) == (
            question["type"] == "multiple"
        )
        # Те же правила, что у вопроса, созданного через API.
        QuestionIn(
            type=question["type"],
            text=question["text"],
            options=[{"text": text, "is_correct": correct} for text, correct in options],
        )

    rm1, rm2, rm3 = migration.RM1_TEST, migration.RM2_TEST, migration.RM3_TEST
    # Ответы из документа «Тесты в Heimdall».
    assert _correct(rm1, 1) == ["SCPC modem"]
    assert _correct(rm1, 2) == ["TDM/SCPC"]
    assert _correct(rm1, 3) == ["На полосу захвата демодулятора"]
    assert _correct(rm1, 4) == ["Оператором станции"]
    assert _correct(rm1, 5) == [
        "192.168.222.222/29",
        "10.0.0.1XX/24, где XX — последние цифры серийного номера модема",
    ]
    assert _correct(rm2, 1) == ["DAMA hub"]
    assert _correct(rm2, 2) == ["TDM/SCPC"]
    assert len(_correct(rm2, 3)) == 3
    assert _correct(rm2, 4) == ["Автоматически по команде от центральной станции"]
    assert _correct(rm2, 5) == ["2040"]
    assert _correct(rm3, 1) == ["На центральной — Star hub (MF hub), на абонентских — Star station"]
    assert _correct(rm3, 2) == ["TDMA (MF-TDMA)"]
    assert _correct(rm3, 3)[0].startswith("Для синхронизации передачи абонентских станций")
    assert _correct(rm3, 4) == ["Оператором станции"]
    assert _correct(rm3, 5) == ["Исходящий маршрут"]


async def _rows(app: FastAPI) -> dict[str, QuizTest]:
    async with app.state.sessionmaker() as db:
        rows = await db.scalars(
            select(QuizTest).options(
                selectinload(QuizTest.questions).selectinload(Question.options)
            )
        )
        return {test.title: test for test in rows}


async def test_entry_tests_replace_knowledge_tests_as_admission(app: FastAPI) -> None:
    async with app.state.engine.begin() as conn:
        await conn.run_sync(knowledge._seed)
    async with app.state.sessionmaker() as db:
        for lab_key, (_, old_title) in migration.RM_TESTS.items():
            test = await db.scalar(select(QuizTest).where(QuizTest.title == old_title))
            assert test is not None
            test.lab_key = lab_key
        await db.commit()

    async with app.state.engine.begin() as conn:
        for _ in range(2):  # повторный запуск ничего не дублирует
            await conn.run_sync(migration._seed)
            await conn.run_sync(migration._make_admissions)

    rows = await _rows(app)
    assert len(rows) == 6
    for lab_key, source in zip(LAB_KEYS, TESTS, strict=True):
        test = rows[source["title"]]
        assert (test.lab_key, test.status, test.discipline) == (lab_key, "published", "skrrss")
        assert (test.time_limit_sec, test.questions_per_attempt) == (300, None)
        assert test.shuffle_questions and test.shuffle_options and test.show_result_to_student
        assert test.pass_thresholds == {"5": 90, "4": 75, "3": 60}
        assert [(q.position, q.type, q.text, q.points) for q in test.questions] == [
            (i, q["type"], q["text"], 1) for i, q in enumerate(source["questions"])
        ]
        for question, expected in zip(test.questions, source["questions"], strict=True):
            assert [(o.text, o.is_correct) for o in question.options] == expected["options"]
    for title in knowledge.TITLES:
        assert (rows[title].lab_key, rows[title].status) == (None, "archived")


async def test_active_lesson_switches_to_entry_tests(app: FastAPI) -> None:
    group_id, _ = await _make_group(app)
    async with app.state.engine.begin() as conn:
        await conn.run_sync(knowledge._seed)
        await conn.run_sync(migration._seed)
    async with app.state.sessionmaker() as db:
        old = {
            title: await db.scalar(select(QuizTest.id).where(QuizTest.title == title))
            for title in (*knowledge.TITLES, *migration.TITLES)
        }
        old_ids = dict(zip(LAB_KEYS, (old[t] for t in knowledge.TITLES), strict=True))
        new_ids = dict(zip(LAB_KEYS, (old[t] for t in migration.TITLES), strict=True))
        now = datetime.now(UTC)

        def lesson(status: str) -> PracticeLesson:
            return PracticeLesson(
                group_id=group_id,
                status=status,
                lab_keys=list(LAB_KEYS),
                test_ids=dict(old_ids),
                rounds=[{}],
                started_at=now,
            )

        active, started, completed = lesson("active"), lesson("active"), lesson("completed")
        db.add_all([active, started, completed])
        await db.flush()
        # На втором занятии тест РМ № 2 уже запускали — он на этом занятии остаётся.
        db.add(
            QuizSession(
                test_id=old_ids["rm2"],
                group_id=group_id,
                starts_at=now,
                lesson_id=started.id,
                lesson_round=1,
            )
        )
        await db.commit()
        lesson_ids = active.id, started.id, completed.id

    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._make_admissions)
    async with app.state.sessionmaker() as db:
        lessons = [await db.get(PracticeLesson, lesson_id) for lesson_id in lesson_ids]
        assert [lesson.test_ids for lesson in lessons if lesson] == [
            new_ids,
            {**new_ids, "rm2": old_ids["rm2"]},
            old_ids,
        ]

    async with app.state.engine.begin() as conn:
        await conn.run_sync(migration._restore_admissions)
    async with app.state.sessionmaker() as db:
        lessons = [await db.get(PracticeLesson, lesson_id) for lesson_id in lesson_ids]
        assert [lesson.test_ids for lesson in lessons if lesson] == [old_ids, old_ids, old_ids]


async def test_migration_downgrade_and_upgrade(app: FastAPI, database_url: str) -> None:
    """Откат 0038 возвращает допуском «проверку знаний», повторный подъём — входное тестирование."""
    async with app.state.engine.begin() as conn:
        await conn.run_sync(knowledge._seed)
    async with app.state.sessionmaker() as db:
        for lab_key, (_, old_title) in migration.RM_TESTS.items():
            test = await db.scalar(select(QuizTest).where(QuizTest.title == old_title))
            assert test is not None
            test.lab_key = lab_key
        await db.commit()
    await _migrate(database_url, "downgrade", "0037")
    await _migrate(database_url, "upgrade", "head")

    def admissions(rows: dict[str, QuizTest]) -> dict[str, str]:
        return {test.lab_key: title for title, test in rows.items() if test.lab_key}

    assert admissions(await _rows(app)) == dict(zip(LAB_KEYS, migration.TITLES, strict=True))

    await _migrate(database_url, "downgrade", "0037")
    rows = await _rows(app)
    assert sorted(rows) == sorted(knowledge.TITLES)
    assert admissions(rows) == dict(zip(LAB_KEYS, knowledge.TITLES, strict=True))
    assert {test.status for test in rows.values()} == {"published"}

    await _migrate(database_url, "upgrade", "head")
    assert admissions(await _rows(app)) == dict(zip(LAB_KEYS, migration.TITLES, strict=True))
