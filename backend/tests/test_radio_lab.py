from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select

from heimdall_server.models import LabParticipant
from tests.test_labs import _make_group, _student_headers


def _station(frequency_khz: int = 14_250, mode: str = "USB", *, powered: bool = True) -> dict:
    return {
        "event_type": "radio_state",
        "payload": {
            "protocol": "radio-emulator",
            "powered": powered,
            "frequency_khz": frequency_khz,
            "mode": mode,
            "ptt": False,
            "observed_at": datetime.now(UTC).isoformat(),
        },
    }


def _transmission(frequency_khz: int = 14_250) -> dict:
    return {
        "event_type": "radio_tx",
        "payload": {"frequency_khz": frequency_khz, "mode": "USB", "duration_ms": 1500},
    }


async def _report(client: AsyncClient, launch_id: int, headers: dict, body: dict) -> None:
    response = await client.post(
        f"/api/student/labs/launches/{launch_id}/observations", headers=headers, json=body
    )
    assert response.status_code == 202, response.text


async def _pair(client: AsyncClient, launch_id: int) -> dict:
    response = await client.get(f"/api/labs/launches/{launch_id}")
    return response.json()["pairs"][0]


async def test_radio_lab_stages_follow_stations_and_transmissions(
    teacher_client: AsyncClient, app
) -> None:
    group_id, students = await _make_group(app)
    launch = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "radio-net-basic",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[1]["id"]]}],
        },
    )
    assert launch.status_code == 201, launch.text
    assert launch.json()["discipline"] == "skrs"
    launch_id = launch.json()["id"]
    first = await _student_headers(teacher_client, students[0])
    second = await _student_headers(teacher_client, students[1])

    command = await teacher_client.get("/api/student/labs/command", headers=first)
    assert command.json()["action"] == "operate_station"
    assert command.json()["discipline"] == "skrs"

    await _report(teacher_client, launch_id, first, _station())
    assert (await _pair(teacher_client, launch_id))["stage"] == "observation_received"

    await _report(teacher_client, launch_id, second, _station())
    pair = await _pair(teacher_client, launch_id)
    assert pair["stage"] == "same_frequency"
    assert pair["members"][0]["device_status"]["protocol"] == "radio-emulator"

    await _report(teacher_client, launch_id, first, _transmission())
    assert (await _pair(teacher_client, launch_id))["stage"] == "exchange_observed"

    # Передача не сбрасывает состояние станции: статус по-прежнему виден.
    pair = await _pair(teacher_client, launch_id)
    assert pair["members"][0]["device_status"]["frequency_khz"] == 14_250

    await _report(teacher_client, launch_id, second, _station(frequency_khz=7_100))
    assert (await _pair(teacher_client, launch_id))["stage"] == "both_stations_on"

    async with app.state.sessionmaker() as db:
        participant = await db.scalar(
            select(LabParticipant).where(LabParticipant.student_id == students[0]["id"])
        )
        assert participant is not None
        participant.last_seen_at = datetime.now(UTC) - timedelta(seconds=20)
        await db.commit()
    stale = await _pair(teacher_client, launch_id)
    assert stale["stage"] == "observation_received"
    assert not stale["members"][0]["is_online"]


async def test_radio_reports_are_validated(teacher_client: AsyncClient, app) -> None:
    group_id, students = await _make_group(app)
    launch = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "radio-net-basic",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[1]["id"]]}],
        },
    )
    launch_id = launch.json()["id"]
    headers = await _student_headers(teacher_client, students[0])

    unknown_mode = _station(mode="XYZ")
    rejected_state = await teacher_client.post(
        f"/api/student/labs/launches/{launch_id}/observations",
        headers=headers,
        json=unknown_mode,
    )
    assert rejected_state.status_code == 422

    zero_duration = {
        "event_type": "radio_tx",
        "payload": {"frequency_khz": 14_250, "mode": "USB", "duration_ms": 0},
    }
    rejected_tx = await teacher_client.post(
        f"/api/student/labs/launches/{launch_id}/observations",
        headers=headers,
        json=zero_duration,
    )
    assert rejected_tx.status_code == 422


async def test_student_cannot_be_in_active_labs_of_both_disciplines(
    teacher_client: AsyncClient, app
) -> None:
    group_id, students = await _make_group(app, student_count=4)
    radio = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "radio-net-basic",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[1]["id"]]}],
        },
    )
    assert radio.status_code == 201, radio.text

    modem = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-20x-link-setup",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[2]["id"]]}],
        },
    )
    assert modem.status_code == 409
