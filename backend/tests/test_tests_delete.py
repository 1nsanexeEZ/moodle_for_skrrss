"""Удаление тестов: запуски и попытки уходят каскадом, оценки в журнале остаются."""

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select

from heimdall_server.models import (
    Attempt,
    AttemptAnswer,
    Grade,
    IntegrityEvent,
    Question,
    QuestionOption,
    Student,
)
from heimdall_server.models import Test as QuizTest
from heimdall_server.models import TestSession as QuizSession
from tests.test_tests import TEST_BODY, _create_published_test, _make_student

RM1 = "r448tn-c-band"
# Всё, что принадлежит тесту и должно исчезнуть вместе с ним.
OWNED_BY_TEST = (QuizTest, Question, QuestionOption, QuizSession, Attempt, AttemptAnswer)


async def _count(app: FastAPI, model: Any) -> int:
    async with app.state.sessionmaker() as db:
        return await db.scalar(select(func.count()).select_from(model)) or 0


async def _start_attempt(
    client: AsyncClient, test_id: int, info: dict
) -> tuple[dict[str, str], dict]:
    """Запускает тест для группы и начинает попытку от имени студента."""
    launch = await client.post(
        "/api/tests/sessions", json={"test_id": test_id, "group_id": info["group_id"]}
    )
    assert launch.status_code == 201, launch.text
    login = await client.post(
        "/api/student/session",
        json={
            "group_name": info["group"],
            "full_name": "Иванов Иван Иванович",
            "code": info["code"],
        },
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = await client.post(
        f"/api/student/sessions/{launch.json()['id']}/attempt", headers=headers
    )
    assert start.status_code == 200, start.text
    return headers, start.json()


async def _answer_all_correct(client: AsyncClient, headers: dict[str, str], state: dict) -> None:
    payloads = {
        "single": lambda q: {
            "selected_option_ids": [
                o["id"] for o in q["options"] if o["text"] == "Согласование антенны"
            ]
        },
        "multiple": lambda q: {
            "selected_option_ids": [o["id"] for o in q["options"] if o["text"] in ("40 м", "20 м")]
        },
        "text": lambda _q: {"text_value": "Heimdall"},
        "number": lambda _q: {"text_value": "14.1"},
    }
    for question in state["questions"]:
        response = await client.put(
            f"/api/student/attempts/{state['attempt_id']}/answers/{question['id']}",
            json=payloads[question["type"]](question),
            headers=headers,
        )
        assert response.status_code == 200, response.text


async def _pass_test(client: AsyncClient, test_id: int, info: dict) -> dict[str, str]:
    headers, state = await _start_attempt(client, test_id, info)
    await _answer_all_correct(client, headers, state)
    submit = await client.post(
        f"/api/student/attempts/{state['attempt_id']}/submit", headers=headers
    )
    assert submit.status_code == 200, submit.text
    assert submit.json()["grade"] == 5
    return headers


async def test_delete_test_with_finished_attempts_keeps_grades(
    teacher_client: AsyncClient, app: FastAPI
) -> None:
    info = await _make_student(app)
    test = await _create_published_test(teacher_client)
    headers = await _pass_test(teacher_client, test["id"], info)
    assert await _count(app, Attempt) == 1
    assert await _count(app, AttemptAnswer) == 4

    response = await teacher_client.delete(f"/api/tests/{test['id']}")
    assert response.status_code == 204, response.text

    for model in OWNED_BY_TEST:
        assert await _count(app, model) == 0, model.__name__
    assert (await teacher_client.get(f"/api/tests/{test['id']}")).status_code == 404

    # Оценка не связана с тестом внешним ключом и остаётся в журнале с названием теста.
    grades = (await teacher_client.get("/api/student/grades", headers=headers)).json()
    assert [(g["source_type"], g["value"], g["title"]) for g in grades] == [
        ("test", 5, TEST_BODY["title"])
    ]
    assert await _count(app, Student) == 1


async def test_delete_test_with_running_attempt_and_violations(
    teacher_client: AsyncClient, app: FastAPI
) -> None:
    info = await _make_student(app)
    test = await _create_published_test(teacher_client)
    headers, state = await _start_attempt(teacher_client, test["id"], info)
    await _answer_all_correct(teacher_client, headers, state)
    event = await teacher_client.post(
        f"/api/student/attempts/{state['attempt_id']}/events",
        json={"type": "window_blur"},
        headers=headers,
    )
    assert event.status_code < 300, event.text
    assert await _count(app, IntegrityEvent) == 1

    response = await teacher_client.delete(f"/api/tests/{test['id']}")
    assert response.status_code == 204, response.text

    for model in (*OWNED_BY_TEST, IntegrityEvent):
        assert await _count(app, model) == 0, model.__name__
    # Незавершённая попытка оценки не даёт, а её приложение получает 404, а не 500.
    assert await _count(app, Grade) == 0
    gone = await teacher_client.get(f"/api/student/attempts/{state['attempt_id']}", headers=headers)
    assert gone.status_code == 404


async def test_delete_admission_test_keeps_grade_and_lifts_requirement(
    teacher_client: AsyncClient, app: FastAPI
) -> None:
    info = await _make_student(app)
    created = await teacher_client.post(
        "/api/tests", json={**TEST_BODY, "discipline": "skrrss", "lab_key": RM1}
    )
    assert created.status_code == 201, created.text
    test_id = created.json()["id"]
    published = await teacher_client.put(
        f"/api/tests/{test_id}", json={**TEST_BODY, "status": "published"}
    )
    assert published.status_code == 200, published.text
    assert published.json()["lab_key"] == RM1

    async def admitted() -> list[bool | None]:
        roster = await teacher_client.get(
            f"/api/labs/groups/{info['group_id']}/students", params={"lab_key": RM1}
        )
        assert roster.status_code == 200, roster.text
        return [student["admitted"] for student in roster.json()]

    assert await admitted() == [False]
    await _pass_test(teacher_client, test_id, info)
    assert await admitted() == [True]

    response = await teacher_client.delete(f"/api/tests/{test_id}")
    assert response.status_code == 204, response.text

    # Допуск считается по попыткам, поэтому вместе с тестом исчезает и само требование:
    # admitted=None означает «допуск к занятию не нужен». Оценка при этом остаётся.
    assert await admitted() == [None]
    async with app.state.sessionmaker() as db:
        grades = list(await db.scalars(select(Grade)))
    assert [(g.source_type, g.source_id, g.value) for g in grades] == [("test", test_id, 5)]


async def test_delete_missing_test_is_404(teacher_client: AsyncClient) -> None:
    response = await teacher_client.delete("/api/tests/999999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Тест не найден"


async def test_bulk_delete_removes_tests_and_keeps_grades(
    teacher_client: AsyncClient, app: FastAPI
) -> None:
    info = await _make_student(app)
    passed = await _create_published_test(teacher_client)
    await _pass_test(teacher_client, passed["id"], info)
    other = (await teacher_client.post("/api/tests", json=TEST_BODY)).json()
    kept = (await teacher_client.post("/api/tests", json=TEST_BODY)).json()

    response = await teacher_client.post(
        "/api/tests/bulk-delete", json={"ids": [passed["id"], other["id"], other["id"]]}
    )
    assert response.status_code == 204, response.text

    assert [t["id"] for t in (await teacher_client.get("/api/tests")).json()] == [kept["id"]]
    assert await _count(app, QuizSession) == 0
    assert await _count(app, Attempt) == 0
    assert await _count(app, AttemptAnswer) == 0
    assert await _count(app, Question) == len(TEST_BODY["questions"])
    assert await _count(app, Grade) == 1


async def test_bulk_delete_is_all_or_nothing(teacher_client: AsyncClient, app: FastAPI) -> None:
    test = (await teacher_client.post("/api/tests", json=TEST_BODY)).json()
    response = await teacher_client.post(
        "/api/tests/bulk-delete", json={"ids": [test["id"], 999999]}
    )
    assert response.status_code == 404, response.text
    assert "999999" in response.json()["detail"]
    assert await _count(app, QuizTest) == 1


@pytest.mark.parametrize("body", [{"ids": []}, {}, {"ids": ["много"]}])
async def test_bulk_delete_validates_body(teacher_client: AsyncClient, body: dict) -> None:
    response = await teacher_client.post("/api/tests/bulk-delete", json=body)
    assert response.status_code == 422


async def test_bulk_delete_requires_teacher(client: AsyncClient) -> None:
    response = await client.post("/api/tests/bulk-delete", json={"ids": [1]})
    assert response.status_code == 401


async def test_new_routes_do_not_shadow_existing(teacher_client: AsyncClient) -> None:
    test = (await teacher_client.post("/api/tests", json=TEST_BODY)).json()
    assert (await teacher_client.get(f"/api/tests/{test['id']}")).status_code == 200
    assert (await teacher_client.get("/api/tests/sessions/list")).status_code == 200
    assert (await teacher_client.get("/api/tests/sessions/999")).status_code == 404
    # Новые пути заняты только под POST: GET по-прежнему разбирается как /{test_id}.
    assert (await teacher_client.get("/api/tests/import")).status_code == 422
    assert (await teacher_client.delete("/api/tests/bulk-delete")).status_code == 422
