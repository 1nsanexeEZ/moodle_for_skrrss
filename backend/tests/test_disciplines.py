from httpx import AsyncClient

from tests.test_labs import _make_group, _student_headers
from tests.test_tests import TEST_BODY

MODEM_TEST = {**TEST_BODY, "title": "Модемы UHP-20X", "discipline": "skrrss"}


async def _publish(client: AsyncClient, test: dict) -> None:
    body = {**TEST_BODY, "title": test["title"], "discipline": test["discipline"]}
    updated = await client.put(f"/api/tests/{test['id']}", json={**body, "status": "published"})
    assert updated.status_code == 200, updated.text


async def test_catalog_and_launches_are_filtered_by_discipline(
    teacher_client: AsyncClient, app
) -> None:
    group_id, students = await _make_group(app)

    catalog = await teacher_client.get("/api/labs/catalog", params={"discipline": "skrrss"})
    # В каталоге только РМ № 1 и РМ № 2; DAMA, SCPC и радиосвязь убраны.
    assert [lab["key"] for lab in catalog.json()] == ["r448tn-c-band", "rm2", "rm3"]
    assert catalog.json()[1]["integration_status"] == "server_polling"
    assert catalog.json()[1]["team_size"] == 4
    assert catalog.json()[0]["team_size"] == 2
    assert catalog.json()[0]["setup"] == "modems"
    radio_catalog = await teacher_client.get("/api/labs/catalog", params={"discipline": "skrs"})
    assert radio_catalog.json() == []
    unknown = await teacher_client.get("/api/labs/catalog", params={"discipline": "unknown"})
    assert unknown.status_code == 422

    launch = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-20x-link-setup",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[1]["id"]]}],
        },
    )
    assert launch.status_code == 201, launch.text
    assert launch.json()["discipline"] == "skrrss"

    modem_launches = await teacher_client.get("/api/labs/launches", params={"discipline": "skrrss"})
    assert [item["id"] for item in modem_launches.json()] == [launch.json()["id"]]
    radio_launches = await teacher_client.get("/api/labs/launches", params={"discipline": "skrs"})
    assert radio_launches.json() == []

    headers = await _student_headers(teacher_client, students[0])
    command = await teacher_client.get("/api/student/labs/command", headers=headers)
    assert command.json()["discipline"] == "skrrss"
    assert command.json()["action"] == "collect_observation"


async def test_pair_size_is_checked_against_lab_catalog(teacher_client: AsyncClient, app) -> None:
    group_id, students = await _make_group(app, student_count=3)
    response = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-20x-link-setup",
            "group_id": group_id,
            "pairs": [{"student_ids": [student["id"] for student in students]}],
        },
    )
    assert response.status_code == 400


async def test_tests_and_sessions_are_scoped_by_discipline(
    teacher_client: AsyncClient, app
) -> None:
    group_id, _ = await _make_group(app)
    radio = await teacher_client.post("/api/tests", json=TEST_BODY)
    assert radio.status_code == 201, radio.text
    assert radio.json()["discipline"] == "skrs"
    modem = await teacher_client.post("/api/tests", json=MODEM_TEST)
    assert modem.json()["discipline"] == "skrrss"

    radio_tests = await teacher_client.get("/api/tests", params={"discipline": "skrs"})
    assert [test["title"] for test in radio_tests.json()] == [TEST_BODY["title"]]

    await _publish(teacher_client, modem.json())
    launch = await teacher_client.post(
        "/api/tests/sessions", json={"test_id": modem.json()["id"], "group_id": group_id}
    )
    assert launch.status_code == 201, launch.text
    assert launch.json()["discipline"] == "skrrss"

    radio_sessions = await teacher_client.get(
        "/api/tests/sessions/list", params={"discipline": "skrs"}
    )
    assert radio_sessions.json() == []
    modem_sessions = await teacher_client.get(
        "/api/tests/sessions/list", params={"discipline": "skrrss"}
    )
    assert [session["id"] for session in modem_sessions.json()] == [launch.json()["id"]]


async def test_update_without_discipline_keeps_it(teacher_client: AsyncClient) -> None:
    created = await teacher_client.post("/api/tests", json=MODEM_TEST)
    test_id = created.json()["id"]

    # Старый редактор не присылает дисциплину: она должна остаться прежней.
    kept = await teacher_client.put(f"/api/tests/{test_id}", json={**TEST_BODY, "status": "draft"})
    assert kept.json()["discipline"] == "skrrss"

    moved = await teacher_client.put(
        f"/api/tests/{test_id}", json={**TEST_BODY, "discipline": "skrs"}
    )
    assert moved.json()["discipline"] == "skrs"


async def test_student_available_tests_follow_discipline(teacher_client: AsyncClient, app) -> None:
    group_id, students = await _make_group(app)
    radio = (await teacher_client.post("/api/tests", json=TEST_BODY)).json()
    modem = (await teacher_client.post("/api/tests", json=MODEM_TEST)).json()
    for test in (radio, modem):
        await _publish(teacher_client, test)
        launch = await teacher_client.post(
            "/api/tests/sessions", json={"test_id": test["id"], "group_id": group_id}
        )
        assert launch.status_code == 201, launch.text

    headers = await _student_headers(teacher_client, students[0])
    radio_available = await teacher_client.get(
        "/api/student/available", params={"discipline": "skrs"}, headers=headers
    )
    assert [item["test_title"] for item in radio_available.json()] == [TEST_BODY["title"]]
    modem_available = await teacher_client.get(
        "/api/student/available", params={"discipline": "skrrss"}, headers=headers
    )
    assert [item["test_title"] for item in modem_available.json()] == [MODEM_TEST["title"]]

    # Старый клиент параметр не передаёт и получает все тесты своей группы.
    everything = await teacher_client.get("/api/student/available", headers=headers)
    assert len(everything.json()) == 2
