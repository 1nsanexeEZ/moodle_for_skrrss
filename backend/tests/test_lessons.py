"""ПРЗ: рассадка по РМ, тестирование по своему РМ, запуск РМ из ПРЗ, режимы подсказок и смены."""

from fastapi import FastAPI
from httpx import AsyncClient

from heimdall_server.services.hint_modes import apply_hint_mode
from heimdall_server.services.lab_tasks import TaskModem, build_task
from heimdall_server.services.lessons import default_seating, rotate
from heimdall_server.services.modem_checks import Link
from heimdall_server.uhp.emulator import Air
from tests.test_labs import _make_group, _student_headers
from tests.test_modem_lab import air, register_modems  # noqa: F401
from tests.test_tests import _create_published_test

RMS = ["r448tn-c-band", "rm2", "rm3"]


def test_rotation_moves_everyone_to_the_next_rm():
    seating = {"r448tn-c-band": [1, 2], "rm2": [3, 4], "rm3": [5, 6]}
    second = rotate(seating, RMS)
    assert second == {"rm2": [1, 2], "rm3": [3, 4], "r448tn-c-band": [5, 6]}
    third = rotate(second, RMS)
    assert third == {"rm3": [1, 2], "r448tn-c-band": [3, 4], "rm2": [5, 6]}
    assert rotate(third, RMS) == seating


def test_default_seating_splits_evenly_and_keeps_extra_students():
    assert default_seating(RMS, [1, 2, 3, 4, 5, 6]) == {
        "r448tn-c-band": [1, 2],
        "rm2": [3, 4],
        "rm3": [5, 6],
    }
    assert default_seating(RMS, [1, 2, 3, 4, 5, 6, 7]) == {
        "r448tn-c-band": [1, 2, 3],
        "rm2": [4, 5],
        "rm3": [6, 7],
    }


def _r448tn_task():
    modems = [
        TaskModem(title="Стол 1", role="station1", is_yours=True, serial_number=None),
        TaskModem(title="Стол 2", role="station2", is_yours=False, serial_number=None),
    ]
    task = build_task("r448tn", 1, modems, Link(medium="bus", translation_khz=0), 1)
    assert task is not None
    return task


def test_hint_modes_cut_the_task():
    full = _r448tn_task()
    (section,) = full.sections
    assert any("\n" in step for step in section.steps)

    assert apply_hint_mode(full, "training") == full
    # Базовые подсказки: те же значения, от шагов — только заголовки по порядку.
    basic = apply_hint_mode(full, "basic")
    assert basic is not None
    (brief,) = basic.sections
    assert brief.params == section.params
    assert brief.steps == [step.split("\n")[0] for step in section.steps]
    assert all("\n" not in step for step in brief.steps)
    # Контроль: только цель и значения.
    control = apply_hint_mode(full, "control")
    assert control is not None
    (bare,) = control.sections
    assert bare.params == section.params and bare.steps == []
    assert "шаги по порядку" not in control.goal
    assert control.goal.startswith("Пара 1")


async def _lesson(teacher_client: AsyncClient, group_id: int, students: list[dict], tests: dict):
    response = await teacher_client.post(
        "/api/lessons",
        json={
            "group_id": group_id,
            "hint_mode": "control",
            "lab_keys": RMS,
            "test_ids": tests,
            "seating": {
                "r448tn-c-band": [students[0]["id"], students[1]["id"]],
                "rm2": [students[2]["id"], students[3]["id"]],
                "rm3": [students[4]["id"], students[5]["id"]],
            },
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_lesson_validation(app: FastAPI, teacher_client: AsyncClient):
    group_id, students = await _make_group(app, 6)
    base = {"group_id": group_id, "lab_keys": RMS}
    same = {"r448tn-c-band": [students[0]["id"]], "rm2": [students[0]["id"]]}
    response = await teacher_client.post("/api/lessons", json={**base, "seating": same})
    assert response.status_code == 400
    assert "одном РМ" in response.json()["detail"]
    response = await teacher_client.post("/api/lessons", json={**base, "seating": {}})
    assert response.status_code == 400
    response = await teacher_client.post(
        "/api/lessons", json={**base, "lab_keys": ["rm2", "rm2"], "seating": {"rm2": [1]}}
    )
    assert response.status_code == 422
    response = await teacher_client.post(
        "/api/lessons",
        json={**base, "seating": {"rm2": [students[0]["id"]]}, "test_ids": {"rm2": 999}},
    )
    assert response.status_code == 400


async def test_lesson_flow(
    app: FastAPI,
    client: AsyncClient,
    teacher_client: AsyncClient,
    air: Air,  # noqa: F811
):
    group_id, students = await _make_group(app, 6)
    rm1_test = await _create_published_test(teacher_client)
    rm2_test = await _create_published_test(teacher_client)
    lesson = await _lesson(
        teacher_client, group_id, students, {"r448tn-c-band": rm1_test["id"], "rm2": rm2_test["id"]}
    )
    assert lesson["current_round"] == 1
    assert [rm["short_title"] for rm in lesson["rms"]] == ["РМ № 1", "РМ № 2", "РМ № 3"]
    assert lesson["rms"][2]["test_id"] is None

    # Тестирование по РМ: у РМ № 3 теста нет, остальным — тест своего РМ.
    response = await teacher_client.post(f"/api/lessons/{lesson['id']}/tests", json={})
    assert response.status_code == 200, response.text
    lesson = response.json()
    rm1, rm2, rm3 = lesson["rounds"][0]["rms"]
    assert rm1["test_session"]["total"] == 2 and rm3["test_session"] is None
    again = await teacher_client.post(f"/api/lessons/{lesson['id']}/tests", json={})
    assert again.status_code == 409

    first = await _student_headers(client, students[0])
    available = (await client.get("/api/student/available", headers=first)).json()
    assert [item["session_id"] for item in available] == [rm1["test_session"]["id"]]
    on_rm3 = await _student_headers(client, students[4])
    assert (await client.get("/api/student/available", headers=on_rm3)).json() == []
    # Чужой тест не открыть и по номеру.
    foreign = await client.post(
        f"/api/student/sessions/{rm2['test_session']['id']}/attempt", headers=first
    )
    assert foreign.status_code == 404

    attempt = (
        await client.post(
            f"/api/student/sessions/{rm1['test_session']['id']}/attempt", headers=first
        )
    ).json()
    submitted = await client.post(
        f"/api/student/attempts/{attempt['attempt_id']}/submit", headers=first
    )
    assert submitted.status_code == 200, submitted.text
    lesson = (await teacher_client.get(f"/api/lessons/{lesson['id']}")).json()
    seat = lesson["rounds"][0]["rms"][0]["students"][0]
    assert seat["student_id"] == students[0]["id"] and seat["test_grade"] == 2
    assert lesson["rounds"][0]["rms"][0]["test_session"]["finished"] == 1

    # Рассадку смены после запуска теста не меняют.
    response = await teacher_client.patch(
        f"/api/lessons/{lesson['id']}", json={"seating": {"rm2": [students[0]["id"]]}}
    )
    assert response.status_code == 409

    # Запуск РМ № 1 из ПРЗ: только обучающиеся этого РМ в этой смене.
    modem_ids = await register_modems(teacher_client, air)

    def launch(student_ids: list[int], hint_mode: str = "control") -> dict:
        return {
            "lab_key": "r448tn-c-band",
            "group_id": group_id,
            "lesson_id": lesson["id"],
            "hint_mode": hint_mode,
            "modem_pairs": [
                {
                    "modems": [
                        {
                            "modem_id": modem_ids[index],
                            "student_id": student_ids[index],
                            "role": role,
                        }
                        for index, role in enumerate(("station1", "station2"))
                    ]
                }
            ],
        }

    wrong = await teacher_client.post(
        "/api/labs/launches", json=launch([students[0]["id"], students[2]["id"]])
    )
    assert wrong.status_code == 400
    response = await teacher_client.post(
        "/api/labs/launches", json=launch([students[0]["id"], students[1]["id"]])
    )
    assert response.status_code == 201, response.text
    started = response.json()
    assert started["hint_mode"] == "control" and started["lesson_round"] == 1

    # Контроль: только задание, без шагов, процента и этапа.
    command = (await client.get("/api/student/labs/command", headers=first)).json()
    assert command["hint_mode"] == "control"
    assert command["stage_title"] is None and command["progress_percent"] == 0
    assert all(section["steps"] == [] for section in command["task"]["sections"])
    assert command["task"]["sections"][0]["params"]

    # Режим меняется на ходу.
    response = await teacher_client.post(
        f"/api/labs/launches/{started['id']}/mode", json={"hint_mode": "basic"}
    )
    assert response.status_code == 200 and response.json()["hint_mode"] == "basic"
    command = (await client.get("/api/student/labs/command", headers=first)).json()
    steps = command["task"]["sections"][0]["steps"]
    assert steps and all("\n" not in step for step in steps)
    assert command["stage_title"]

    grade = await teacher_client.post(
        f"/api/labs/launches/{started['id']}/grades",
        json={"grades": [{"student_id": students[0]["id"], "value": 5}]},
    )
    assert grade.status_code == 200, grade.text
    lesson = (await teacher_client.get(f"/api/lessons/{lesson['id']}")).json()
    rm1 = lesson["rounds"][0]["rms"][0]
    assert rm1["launch"] == {"id": started["id"], "status": "active", "hint_mode": "basic"}
    assert rm1["students"][0]["lab_grade"] == 5
    assert rm1["students"][0]["suggested_grade"] is not None

    # Следующая смена: тесты и РМ закрываются, обучающиеся переходят на следующее РМ.
    response = await teacher_client.post(f"/api/lessons/{lesson['id']}/rotate")
    assert response.status_code == 200, response.text
    lesson = response.json()
    assert lesson["current_round"] == 2
    first_round, second_round = lesson["rounds"]
    assert first_round["rms"][0]["launch"]["status"] == "completed"
    assert first_round["rms"][1]["test_session"]["status"] == "closed"
    assert [seat["student_id"] for seat in second_round["rms"][1]["students"]] == [
        students[0]["id"],
        students[1]["id"],
    ]
    assert [seat["student_id"] for seat in second_round["rms"][0]["students"]] == [
        students[4]["id"],
        students[5]["id"],
    ]
    assert first_round["rms"][0]["students"][0]["lab_grade"] == 5

    # В новой смене до запусков рассадку можно поправить.
    seating = {
        "r448tn-c-band": [students[4]["id"]],
        "rm2": [students[0]["id"], students[1]["id"], students[5]["id"]],
        "rm3": [students[2]["id"], students[3]["id"]],
    }
    response = await teacher_client.patch(f"/api/lessons/{lesson['id']}", json={"seating": seating})
    assert response.status_code == 200, response.text
    assert len(response.json()["rounds"][1]["rms"][1]["students"]) == 3

    listing = (await teacher_client.get("/api/lessons")).json()
    assert listing[0]["rm_titles"] == ["РМ № 1", "РМ № 2", "РМ № 3"]
    assert listing[0]["student_count"] == 6

    response = await teacher_client.post(f"/api/lessons/{lesson['id']}/close")
    assert response.status_code == 200 and response.json()["status"] == "completed"
    response = await teacher_client.post(f"/api/lessons/{lesson['id']}/tests", json={})
    assert response.status_code == 409


async def test_lesson_tests_default_to_rm_admission(app: FastAPI, teacher_client: AsyncClient):
    """Перед РМ обучающийся пишет его тест-допуск: без test_ids занятие берёт допуски РМ."""
    from heimdall_server.models import Test

    group_id, students = await _make_group(app, 6)
    rm1_test = await _create_published_test(teacher_client)
    async with app.state.sessionmaker() as db:
        test = await db.get(Test, rm1_test["id"])
        assert test is not None
        test.lab_key = "r448tn-c-band"
        await db.commit()
    response = await teacher_client.post(
        "/api/lessons",
        json={
            "group_id": group_id,
            "lab_keys": RMS,
            "seating": {"r448tn-c-band": [students[0]["id"]], "rm2": [students[1]["id"]]},
        },
    )
    assert response.status_code == 201, response.text
    lesson = response.json()
    assert [rm["test_id"] for rm in lesson["rms"]] == [rm1_test["id"], None, None]
    seat = lesson["rounds"][0]["rms"][0]["students"][0]
    assert seat["admitted"] is None


async def test_group_332_roster_includes_quick_lesson_cadets(app: FastAPI, database_url: str):
    """Группа 332 — полный список (0033, 0034), шесть обучающихся быстрого занятия в нём."""
    from sqlalchemy import select

    from heimdall_server.models import Group, Student
    from tests.test_demo_data import _migrate

    await _migrate(database_url, "downgrade", "0032")
    await _migrate(database_url, "upgrade", "head")
    async with app.state.sessionmaker() as db:
        names = {
            student.full_name
            for student in await db.scalars(select(Student).join(Group).where(Group.name == "332"))
        }
    assert len(names) == 19
    assert {"Атмачиди Дмитрий Панаётович", "Шапаков Климентий Эдуардович"} <= names
    assert {
        "Атаманчук Егор Игоревич",
        "Галиев Рафаэль Радикович",
        "Жиляева Валерия Алексеевна",
        "Максимова Виктория Вадимовна",
        "Тормышов Степан Сергеевич",
        "Шаройко Александр Сергеевич",
    } <= names
