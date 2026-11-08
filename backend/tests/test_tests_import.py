"""Загрузка тестов из JSON-файла: добавляются только тесты и только все сразу."""

import json
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import func, select

from heimdall_server.api import tests as tests_api
from heimdall_server.models import Base, Grade, Question, QuestionOption
from heimdall_server.models import Test as QuizTest
from tests.test_tests import TEST_BODY, _make_student

BAD_QUESTION = {"type": "single", "text": "Вопрос без правильного", "options": []}
TEST_TABLES = {"tests", "questions", "question_options"}


def _named(title: str, **extra: Any) -> dict:
    return {**TEST_BODY, "title": title, **extra}


async def _upload(
    client: AsyncClient, payload: Any, params: dict[str, str] | None = None
) -> Response:
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return await client.post(
        "/api/tests/import",
        files={"file": ("tests.json", raw, "application/json")},
        params=params,
    )


async def _test_count(app: FastAPI) -> int:
    async with app.state.sessionmaker() as db:
        return await db.scalar(select(func.count()).select_from(QuizTest)) or 0


@pytest.mark.parametrize(
    ("wrap", "titles"),
    [
        (lambda tests: tests[0], ["Первый"]),
        (lambda tests: tests, ["Первый", "Второй"]),
        (lambda tests: {"tests": tests}, ["Первый", "Второй"]),
    ],
    ids=["object", "list", "wrapper"],
)
async def test_import_accepts_all_file_shapes(
    teacher_client: AsyncClient, wrap: Any, titles: list[str]
) -> None:
    response = await _upload(teacher_client, wrap([_named("Первый"), _named("Второй")]))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["created"] == len(titles)
    assert [item["title"] for item in body["tests"]] == titles

    listed = (await teacher_client.get("/api/tests")).json()
    assert {item["id"] for item in listed} == {item["id"] for item in body["tests"]}


async def test_import_stores_test_like_editor(teacher_client: AsyncClient) -> None:
    uploaded = await _upload(teacher_client, _named("Файловый", time_limit_sec=600))
    assert uploaded.status_code == 201, uploaded.text
    from_file = (await teacher_client.get(f"/api/tests/{uploaded.json()['tests'][0]['id']}")).json()

    created = await teacher_client.post("/api/tests", json=_named("Файловый", time_limit_sec=600))
    assert created.status_code == 201, created.text

    def comparable(test: dict) -> dict:
        questions = [
            {
                **{k: v for k, v in q.items() if k != "id"},
                "options": [{k: v for k, v in o.items() if k != "id"} for o in q["options"]],
            }
            for q in test["questions"]
        ]
        skipped = ("id", "created_at", "questions")
        return {**{k: v for k, v in test.items() if k not in skipped}, "questions": questions}

    assert comparable(from_file) == comparable(created.json())
    assert from_file["status"] == "draft"
    assert len(from_file["questions"]) == len(TEST_BODY["questions"])


async def test_import_discipline_priority(teacher_client: AsyncClient) -> None:
    async def imported(params: dict[str, str] | None, **fields: Any) -> str:
        response = await _upload(teacher_client, _named("Дисциплина", **fields), params)
        assert response.status_code == 201, response.text
        test_id = response.json()["tests"][0]["id"]
        return (await teacher_client.get(f"/api/tests/{test_id}")).json()["discipline"]

    assert await imported(None) == "skrs"
    assert await imported({"discipline": "skrrss"}) == "skrrss"
    assert await imported({"discipline": "skrrss"}, discipline="skrs") == "skrs"

    unknown = await _upload(teacher_client, _named("Дисциплина"), {"discipline": "biology"})
    assert unknown.status_code == 422


async def test_import_is_all_or_nothing_and_names_the_problem(
    teacher_client: AsyncClient, app: FastAPI
) -> None:
    bad = _named("Сломанный", questions=[TEST_BODY["questions"][0], BAD_QUESTION])
    response = await _upload(teacher_client, [_named("Хороший"), bad, _named("Ещё хороший")])
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert "Тест № 2 («Сломанный»), вопрос № 2" in detail
    assert "Нужно минимум два варианта ответа" in detail
    assert await _test_count(app) == 0


@pytest.mark.parametrize(
    ("patch", "expected"),
    [
        ({"title": None}, "поле title: ожидается строка"),
        ({"title": "  "}, "поле title: значение не может быть пустым"),
        ({"time_limit_sec": 1}, "поле time_limit_sec: значение должно быть не меньше 10"),
        ({"time_limit_sec": "час"}, "поле time_limit_sec: ожидается целое число"),
        ({"discipline": "biology"}, "поле discipline: допустимые значения: 'skrrss', 'skrs'"),
        ({"questions": "нет"}, "поле questions: ожидается список"),
        ({"thresholds": {"five": 10}}, "поле thresholds: Пороги должны убывать"),
        (
            {"questions": [{"text": "Без типа"}]},
            "вопрос № 1, поле type: обязательное поле не заполнено",
        ),
        (
            {"questions": [{"type": "text", "text": "?", "accepted_answers": [""]}]},
            "вопрос № 1, ответ № 1: значение не может быть пустым",
        ),
    ],
)
async def test_import_explains_field_errors_in_russian(
    teacher_client: AsyncClient, patch: dict, expected: str
) -> None:
    response = await _upload(teacher_client, {**_named("Тест"), **patch})
    assert response.status_code == 422, response.text
    assert expected in response.json()["detail"]


async def test_import_missing_title_and_non_object_item(teacher_client: AsyncClient) -> None:
    no_title = {k: v for k, v in TEST_BODY.items() if k != "title"}
    response = await _upload(teacher_client, [no_title, 42])
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert "Тест № 1, поле title: обязательное поле не заполнено" in detail
    assert "Тест № 2: ожидается объект с полями" in detail


async def test_import_limits_listed_errors(teacher_client: AsyncClient) -> None:
    response = await _upload(teacher_client, [_named(" ") for _ in range(7)])
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert "Тест № 5" in detail
    assert "Тест № 6" not in detail
    assert "и ещё ошибок: 2" in detail


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"not json",
        b"\xff\xfe",
        b'{"title": NaN}',
        b"[" * 200_000,
        [],
        {"tests": []},
        {"tests": "много"},
        "строка",
        7,
    ],
    ids=[
        "empty",
        "text",
        "not-utf8",
        "nan",
        "too-deep",
        "empty-list",
        "empty-wrapper",
        "wrapper-not-list",
        "string",
        "number",
    ],
)
async def test_import_rejects_bad_file(
    teacher_client: AsyncClient, app: FastAPI, payload: Any
) -> None:
    response = await _upload(teacher_client, payload)
    assert response.status_code == 400, response.text
    assert isinstance(response.json()["detail"], str)
    assert await _test_count(app) == 0


async def test_import_accepts_utf8_bom(teacher_client: AsyncClient) -> None:
    raw = b"\xef\xbb\xbf" + json.dumps(_named("С BOM"), ensure_ascii=False).encode()
    response = await _upload(teacher_client, raw)
    assert response.status_code == 201, response.text


async def test_import_rejects_too_large_file(
    teacher_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tests_api, "MAX_IMPORT_SIZE", 16)
    response = await _upload(teacher_client, _named("Большой"))
    assert response.status_code == 413
    assert response.json()["detail"] == "Файл больше 5 МБ"


@pytest.mark.parametrize(
    "bad",
    [
        _named("Символ \u0000 в названии"),
        _named("Огромная выборка", questions_per_attempt=10**12),
    ],
    ids=["nul-char", "int-overflow"],
)
async def test_import_rolls_back_when_database_rejects(
    teacher_client: AsyncClient, app: FastAPI, bad: dict
) -> None:
    response = await _upload(teacher_client, [_named("Хороший"), bad])
    assert response.status_code == 400, response.text
    assert "Ни один тест не добавлен" in response.json()["detail"]
    async with app.state.sessionmaker() as db:
        for model in (QuizTest, Question, QuestionOption):
            assert await db.scalar(select(func.count()).select_from(model)) == 0


async def test_import_requires_teacher(client: AsyncClient, app: FastAPI) -> None:
    response = await _upload(client, _named("Без входа"))
    assert response.status_code == 401
    assert await _test_count(app) == 0


async def test_import_is_closed_to_students(teacher_client: AsyncClient, app: FastAPI) -> None:
    info = await _make_student(app)
    login = await teacher_client.post(
        "/api/student/session",
        json={
            "group_name": info["group"],
            "full_name": "Иванов Иван Иванович",
            "code": info["code"],
        },
    )
    assert login.status_code == 200, login.text
    teacher_client.cookies.clear()
    response = await teacher_client.post(
        "/api/tests/import",
        files={"file": ("tests.json", json.dumps(_named("Студент")).encode(), "application/json")},
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 401
    assert await _test_count(app) == 0


async def test_import_changes_only_test_tables(teacher_client: AsyncClient, app: FastAPI) -> None:
    info = await _make_student(app)
    async with app.state.sessionmaker() as db:
        db.add(Grade(student_id=info["student_id"], value=4, source_type="manual", title="Опрос"))
        await db.commit()
    existing = await teacher_client.post("/api/tests", json=_named("Уже был"))
    assert existing.status_code == 201, existing.text

    async def other_tables() -> dict[str, list[str]]:
        async with app.state.engine.connect() as conn:
            return {
                table.name: sorted(map(str, (await conn.execute(select(table))).all()))
                for table in Base.metadata.sorted_tables
                if table.name not in TEST_TABLES
            }

    before = await other_tables()
    assert before["groups"] and before["students"] and before["grades"]

    response = await _upload(teacher_client, [_named("Новый 1"), _named("Новый 2")])
    assert response.status_code == 201, response.text

    assert await other_tables() == before
    assert await _test_count(app) == 3
    kept = await teacher_client.get(f"/api/tests/{existing.json()['id']}")
    assert kept.json()["title"] == "Уже был"
