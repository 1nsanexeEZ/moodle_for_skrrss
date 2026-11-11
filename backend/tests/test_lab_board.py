"""Борда идущих практических занятий: все активные запуски одним запросом."""

from fastapi import FastAPI
from httpx import AsyncClient

from heimdall_server.services.modem_poller import ModemPoller
from heimdall_server.uhp.emulator import Air
from tests.test_labs import _make_group
from tests.test_modem_lab import air, launch_body, register_modems

__all__ = ["air"]  # фикстура модемов из test_modem_lab


async def test_board_shows_only_running_launches(
    app: FastAPI, teacher_client: AsyncClient, air: Air
) -> None:
    empty = await teacher_client.get("/api/labs/board")
    assert empty.status_code == 200, empty.text
    assert empty.json()["launches"] == []

    poller: ModemPoller = app.state.modem_poller
    group_id, students = await _make_group(app, student_count=6)
    modem_ids = await register_modems(teacher_client, air)
    await poller.poll_due()

    modem_launch = await teacher_client.post(
        "/api/labs/launches", json=launch_body(group_id, modem_ids, students)
    )
    assert modem_launch.status_code == 201, modem_launch.text
    radio_launch = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "radio-net-basic",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[4]["id"], students[5]["id"]]}],
        },
    )
    assert radio_launch.status_code == 201, radio_launch.text

    board = (await teacher_client.get("/api/labs/board")).json()
    assert board["now"]
    assert [launch["id"] for launch in board["launches"]] == [
        modem_launch.json()["id"],
        radio_launch.json()["id"],
    ]
    modems, radio = board["launches"]
    assert modems["lab_title"] == modem_launch.json()["lab_title"]
    assert modems["group_name"] == "334"
    assert modems["setup"] == "modems"

    # Пара 1 со связью с прошлой группы: процент, этап и кто за каким модемом.
    first, second = modems["pairs"]
    assert first["percent"] == 85
    assert first["start_percent"] == 85
    assert first["stage"] == "routing"
    assert first["stage_title"]
    assert [stage["passed"] <= stage["total"] for stage in first["stages"]] == [True] * len(
        first["stages"]
    )
    assert [modem["title"] for modem in first["modems"]] == ["Стол 1", "Стол 2"]
    assert [modem["student_name"] for modem in first["modems"]] == ["Студент1 И.", "Студент2 И."]
    assert all(modem["state"] == "online" and modem["error"] is None for modem in first["modems"])
    assert [member["short_name"] for member in first["members"]] == ["Студент1 И.", "Студент2 И."]
    # Второй модем пары 2 ведёт напарник.
    assert second["percent"] == 0
    assert second["modems"][1]["student_name"] is None

    # Занятие с клиентом: без модемов и без процента, этап — ключ.
    assert radio["discipline"] == "skrs"
    assert radio["setup"] == "students"
    (pair,) = radio["pairs"]
    assert pair["modems"] == [] and pair["stages"] == [] and pair["stage_title"] is None
    assert pair["stage"] == "waiting_for_client"
    assert [member["is_online"] for member in pair["members"]] == [False, False]

    only_skrs = (await teacher_client.get("/api/labs/board?discipline=skrs")).json()
    assert [launch["id"] for launch in only_skrs["launches"]] == [radio_launch.json()["id"]]

    # Завершённое занятие с борды пропадает.
    closed = await teacher_client.post(f"/api/labs/launches/{radio_launch.json()['id']}/close")
    assert closed.status_code == 200
    board = (await teacher_client.get("/api/labs/board")).json()
    assert [launch["id"] for launch in board["launches"]] == [modem_launch.json()["id"]]


async def test_board_is_for_teacher_only(client: AsyncClient) -> None:
    assert (await client.get("/api/labs/board")).status_code == 401
