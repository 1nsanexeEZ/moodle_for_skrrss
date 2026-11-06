"""Допуск к практическому занятию (РМ): без сданного теста-допуска студента не назначить."""

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from heimdall_server.models import Attempt
from heimdall_server.models import TestSession as QuizSession
from heimdall_server.services.lab_catalog import LABS_BY_KEY
from heimdall_server.uhp.emulator import Air
from tests.test_labs import _make_group
from tests.test_modem_lab import air, register_modems  # noqa: F401
from tests.test_tests import TEST_BODY

RM1 = "r448tn-c-band"


def _launch_body(group_id: int, modem_ids: list[int], students: list[dict]) -> dict:
    return {
        "lab_key": RM1,
        "group_id": group_id,
        "modem_pairs": [
            {
                "modems": [
                    {"modem_id": modem_ids[0], "student_id": students[0]["id"], "role": "station1"},
                    {"modem_id": modem_ids[1], "student_id": students[1]["id"], "role": "station2"},
                ]
            }
        ],
    }


async def _finish_attempt(app: FastAPI, test_id: int, group_id: int, student_id: int, grade: int):
    now = datetime.now(UTC)
    async with app.state.sessionmaker() as db:
        session = QuizSession(test_id=test_id, group_id=group_id, starts_at=now)
        db.add(session)
        await db.flush()
        db.add(
            Attempt(
                session_id=session.id,
                student_id=student_id,
                status="submitted",
                started_at=now,
                deadline_at=now,
                finished_at=now,
                grade=grade,
            )
        )
        await db.commit()


async def test_lab_needs_passed_admission_test(
    app: FastAPI,
    teacher_client: AsyncClient,
    air: Air,  # noqa: F811
) -> None:
    group_id, students = await _make_group(app)
    modem_ids = await register_modems(teacher_client, air)
    await app.state.modem_poller.poll_due()

    created = await teacher_client.post(
        "/api/tests",
        json={**TEST_BODY, "title": "Допуск к РМ № 1", "discipline": "skrrss", "lab_key": RM1},
    )
    assert created.status_code == 201, created.text
    test = created.json()
    assert test["lab_key"] == RM1
    # Редактор без поля lab_key допуск не сбрасывает.
    updated = await teacher_client.put(
        f"/api/tests/{test['id']}", json={**TEST_BODY, "title": "Допуск к РМ № 1"}
    )
    assert updated.json()["lab_key"] == RM1
    listed = await teacher_client.get("/api/tests", params={"discipline": "skrrss"})
    assert [item["lab_key"] for item in listed.json()] == [RM1]

    catalog = (await teacher_client.get("/api/labs/catalog")).json()
    rm1 = next(lab for lab in catalog if lab["key"] == RM1)
    assert [item["title"] for item in rm1["admission_tests"]] == ["Допуск к РМ № 1"]

    # Никто не сдал: запуск отклонён с фамилиями.
    response = await teacher_client.post(
        "/api/labs/launches", json=_launch_body(group_id, modem_ids, students)
    )
    assert response.status_code == 409
    assert "Студент1" in response.json()["detail"] and "Студент2" in response.json()["detail"]

    # Двойка допуска не даёт.
    await _finish_attempt(app, test["id"], group_id, students[0]["id"], 4)
    await _finish_attempt(app, test["id"], group_id, students[1]["id"], 2)
    roster = await teacher_client.get(
        f"/api/labs/groups/{group_id}/students", params={"lab_key": RM1}
    )
    admitted = {student["id"]: student["admitted"] for student in roster.json()}
    assert admitted[students[0]["id"]] is True
    assert admitted[students[1]["id"]] is False
    response = await teacher_client.post(
        "/api/labs/launches", json=_launch_body(group_id, modem_ids, students)
    )
    assert response.status_code == 409
    assert "Студент2" in response.json()["detail"]
    assert "Студент1" not in response.json()["detail"]

    await _finish_attempt(app, test["id"], group_id, students[1]["id"], 3)
    response = await teacher_client.post(
        "/api/labs/launches", json=_launch_body(group_id, modem_ids, students)
    )
    assert response.status_code == 201, response.text

    # Без занятия в запросе отметка допуска не считается.
    plain = await teacher_client.get(f"/api/labs/groups/{group_id}/students")
    assert {student["admitted"] for student in plain.json()} == {None}

    # Допуск можно снять.
    cleared = await teacher_client.put(
        f"/api/tests/{test['id']}", json={**TEST_BODY, "lab_key": None}
    )
    assert cleared.json()["lab_key"] is None


async def test_planned_lab_cannot_be_launched(
    app: FastAPI, teacher_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    planned = LABS_BY_KEY["rm2"].model_copy(update={"integration_status": "planned"})
    monkeypatch.setitem(LABS_BY_KEY, "rm2", planned)
    group_id, students = await _make_group(app)
    response = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "rm2",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[1]["id"]]}],
        },
    )
    assert response.status_code == 409
    assert "в разработке" in response.json()["detail"]


async def test_teacher_can_launch_without_admission_on_purpose(
    app: FastAPI,
    teacher_client: AsyncClient,
    air: Air,  # noqa: F811
) -> None:
    group_id, students = await _make_group(app)
    modem_ids = await register_modems(teacher_client, air)
    await app.state.modem_poller.poll_due()
    created = await teacher_client.post(
        "/api/tests",
        json={**TEST_BODY, "title": "Допуск к РМ № 1", "discipline": "skrrss", "lab_key": RM1},
    )
    assert created.status_code == 201, created.text

    body = _launch_body(group_id, modem_ids, students)
    refused = await teacher_client.post("/api/labs/launches", json=body)
    assert refused.status_code == 409
    # Преподаватель видит предупреждение и всё равно начинает занятие.
    launched = await teacher_client.post(
        "/api/labs/launches", json={**body, "allow_without_admission": True}
    )
    assert launched.status_code == 201, launched.text
