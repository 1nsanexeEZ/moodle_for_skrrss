import pytest
from httpx import AsyncClient

from heimdall_server.models import LabModem
from heimdall_server.services.lab_catalog import RM2_LAB, RM3_LAB
from tests.test_labs import _make_group, _student_headers


@pytest.mark.parametrize(
    ("lab_key", "role", "model"),
    [
        ("r448tn-c-band", "station2", "UHP-1000"),
        (RM2_LAB.key, "rm2_station2", "UHP-200"),
        (RM3_LAB.key, "rm3_hub", "CDM-840"),
    ],
)
async def test_solo_launch_delivers_one_modem_and_reserves_it(
    teacher_client: AsyncClient, app, lab_key: str, role: str, model: str
) -> None:
    group_id, students = await _make_group(app)
    async with app.state.sessionmaker() as db:
        modem = LabModem(title="Свободный модем", address="10.10.10.120", model=model)
        db.add(modem)
        await db.commit()
    slot = {"modem_id": modem.id, "student_id": students[0]["id"], "role": role}
    body = {
        "lab_key": lab_key,
        "group_id": group_id,
        "solo": True,
        "allow_without_admission": True,
        "modem_pairs": [{"modems": [slot], "frequency_plan": 1}],
    }
    regular = await teacher_client.post("/api/labs/launches", json={**body, "solo": False})
    assert regular.status_code in (400, 422), regular.text
    launched = await teacher_client.post("/api/labs/launches", json=body)
    assert launched.status_code == 201, launched.text
    launch = launched.json()
    assert launch["solo"] is True
    assert len(launch["pairs"][0]["modems"]) == 1
    assert launch["pairs"][0]["modems"][0]["role"] == role
    assert launch["pairs"][0]["progress"] is not None

    template = await teacher_client.get(
        "/api/labs/modem-layout", params={"group_id": group_id, "lab_key": lab_key}
    )
    assert template.status_code == 200, template.text
    assert template.json()["source_launch_id"] is None

    headers = await _student_headers(teacher_client, students[0])
    command = await teacher_client.get("/api/student/labs/command", headers=headers)
    assert command.status_code == 200, command.text
    data = command.json()
    assert len(data["modems"]) == 1
    assert len(data["task"]["sections"]) == 1
    assert "без вхождения в связь" in data["task"]["goal"]
    assert any("выключ" in step.lower() for step in data["task"]["sections"][0]["steps"])

    busy = await teacher_client.post(
        "/api/labs/launches",
        json={**body, "modem_pairs": [{"modems": [{**slot, "student_id": students[1]["id"]}]}]},
    )
    assert busy.status_code == 409, busy.text
