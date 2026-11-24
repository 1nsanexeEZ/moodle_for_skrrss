from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from httpx import AsyncClient
from sqlalchemy import update

from heimdall_server.models import (
    Group,
    LabLaunch,
    LabPair,
    LabPairModem,
    LabParticipant,
    Student,
    StudentNetInfo,
)

ETHERNET = {
    "adapter": "Ethernet",
    "address": "192.168.1.2",
    "mask": "255.255.255.0",
    "gateway": "192.168.1.1",
}


async def _students(app) -> list[int]:
    async with app.state.sessionmaker() as db:
        group = Group(name="333")
        db.add(group)
        await db.flush()
        people = [
            Student(group_id=group.id, last_name="Иванов", first_name="Иван", code="AAAA"),
            Student(group_id=group.id, last_name="Петров", first_name="Пётр", code="BBBB"),
            Student(group_id=group.id, last_name="Сидоров", first_name="Сидор", code="CCCC"),
        ]
        db.add_all(people)
        await db.commit()
        return [student.id for student in people]


async def _login(client: AsyncClient, name: str, code: str) -> dict[str, str]:
    response = await client.post(
        "/api/student/session", json={"group_name": "333", "full_name": name, "code": code}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _device(device_id: str, name: str) -> dict[str, str]:
    return {"X-Heimdall-Device-Id": device_id, "X-Heimdall-Device-Name": quote(name)}


async def _launch(app, lab_key: str, members: list[int], seat: tuple[str, int] | None = None):
    """Идущий запуск с одной парой; seat — (ID компьютера, обучающийся) за модемом пары."""
    async with app.state.sessionmaker() as db:
        group_id = (await db.get(Student, members[0])).group_id
        launch = LabLaunch(lab_key=lab_key, group_id=group_id, started_at=datetime.now(UTC))
        db.add(launch)
        await db.flush()
        pair = LabPair(launch_id=launch.id, position=1)
        db.add(pair)
        await db.flush()
        db.add_all(LabParticipant(pair_id=pair.id, student_id=s) for s in members)
        if seat:
            db.add(
                LabPairModem(
                    pair_id=pair.id,
                    position=2,
                    modem_title="UHP-103",
                    student_id=seat[1],
                    device_id=seat[0],
                    device_name="AUD-PC07",
                )
            )
        await db.commit()
        return launch.id


async def test_teacher_sees_each_computer_with_its_workplace(
    teacher_client: AsyncClient, app
) -> None:
    ivanov, petrov, sidorov = await _students(app)
    rm3 = await _launch(app, "rm3", [ivanov], seat=("pc-7", ivanov))
    rm1 = await _launch(app, "r448tn-c-band", [petrov])

    second = {**ETHERNET, "adapter": "Ethernet 2", "address": "10.10.10.57", "gateway": None}
    for name, code, device, adapters in (
        ("Иванов Иван", "AAAA", _device("pc-7", "AUD-PC07"), [ETHERNET, second]),
        ("Петров Пётр", "BBBB", _device("pc-3", "АУД-3"), [ETHERNET]),
        ("Сидоров Сидор", "CCCC", _device("pc-11", "AUD-PC11"), []),
    ):
        headers = await _login(teacher_client, name, code) | device
        response = await teacher_client.post(
            "/api/student/netinfo", json={"adapters": adapters}, headers=headers
        )
        assert response.status_code == 204, response.text

    board = await teacher_client.get("/api/netinfo")
    assert board.status_code == 200, board.text
    rows = board.json()["rows"]
    assert [(r["workplace"], r["launch_id"], r["full_name"], r["device_name"]) for r in rows] == [
        ("РМ № 1, пара 1", rm1, "Петров Пётр", "АУД-3"),
        ("РМ № 3, группа 1, UHP-103", rm3, "Иванов Иван", "AUD-PC07"),
        (None, None, "Сидоров Сидор", "AUD-PC11"),
    ]
    assert rows[1]["adapters"] == [ETHERNET, second]
    assert rows[1]["group_name"] == "333"
    assert {r["student_id"] for r in rows} == {ivanov, petrov, sidorov}


async def test_snapshot_is_replaced_and_old_ones_are_hidden(
    teacher_client: AsyncClient, app
) -> None:
    await _students(app)
    headers = await _login(teacher_client, "Иванов Иван", "AAAA") | _device("pc-7", "PC")
    for address in ("192.168.1.2", "192.168.1.5"):
        adapters = [{**ETHERNET, "address": address}]
        response = await teacher_client.post(
            "/api/student/netinfo", json={"adapters": adapters}, headers=headers
        )
        assert response.status_code == 204
    rows = (await teacher_client.get("/api/netinfo")).json()["rows"]
    assert [r["adapters"][0]["address"] for r in rows] == ["192.168.1.5"]

    async with app.state.sessionmaker() as db:
        await db.execute(
            update(StudentNetInfo).values(reported_at=datetime.now(UTC) - timedelta(minutes=11))
        )
        await db.commit()
    assert (await teacher_client.get("/api/netinfo")).json()["rows"] == []


async def test_bad_addresses_are_rejected_and_teacher_endpoint_is_closed(
    client: AsyncClient, app
) -> None:
    await _students(app)
    headers = await _login(client, "Иванов Иван", "AAAA")
    for bad in (
        {**ETHERNET, "address": "192.168.1.300"},
        {**ETHERNET, "mask": "255.0.255.0"},
        {**ETHERNET, "gateway": "шлюз"},
    ):
        response = await client.post(
            "/api/student/netinfo", json={"adapters": [bad]}, headers=headers
        )
        assert response.status_code == 422, bad
    too_many = [ETHERNET] * 17
    response = await client.post(
        "/api/student/netinfo", json={"adapters": too_many}, headers=headers
    )
    assert response.status_code == 422

    # Маска приходит и длиной префикса; без ID компьютера строка одна на обучающегося.
    response = await client.post(
        "/api/student/netinfo", json={"adapters": [{**ETHERNET, "mask": "24"}]}, headers=headers
    )
    assert response.status_code == 204

    assert (await client.post("/api/student/netinfo", json={"adapters": []})).status_code == 401
    assert (await client.get("/api/netinfo", headers=headers)).status_code == 401
