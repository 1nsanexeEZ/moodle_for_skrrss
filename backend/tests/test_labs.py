from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select

from heimdall_server.models import Group, LabParticipant, Student


async def _make_group(app, student_count: int = 4) -> tuple[int, list[dict[str, int | str]]]:
    async with app.state.sessionmaker() as db:
        group = Group(name="334")
        db.add(group)
        await db.flush()
        students = [
            Student(
                group_id=group.id,
                last_name=f"Студент{index}",
                first_name="Иван",
                middle_name=None,
                code=f"{index:04d}",
            )
            for index in range(1, student_count + 1)
        ]
        db.add_all(students)
        await db.commit()
        return group.id, [
            {
                "id": student.id,
                "name": student.full_name,
                "code": student.code,
            }
            for student in students
        ]


async def _student_headers(client: AsyncClient, student: dict[str, int | str]) -> dict[str, str]:
    response = await client.post(
        "/api/student/session",
        json={
            "group_name": "334",
            "full_name": student["name"],
            "code": student["code"],
        },
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_teacher_can_start_lab_with_selected_pairs_and_students_receive_command(
    teacher_client: AsyncClient, app
) -> None:
    group_id, students = await _make_group(app)
    catalog = await teacher_client.get("/api/labs/catalog")
    assert catalog.status_code == 200
    assert catalog.json()[0]["key"] == "uhp-200-link-setup"
    assert catalog.json()[0]["integration_status"] == "simulator"

    roster = await teacher_client.get(f"/api/labs/groups/{group_id}/students")
    assert roster.status_code == 200
    assert len(roster.json()) == 4

    launch = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-200-link-setup",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[1]["id"]]}],
        },
    )
    assert launch.status_code == 201, launch.text
    launch_data = launch.json()
    assert launch_data["status"] == "active"
    assert len(launch_data["pairs"]) == 1
    assert len(launch_data["pairs"][0]["members"]) == 2

    conflicting_launch = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-200-link-setup",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], students[2]["id"]]}],
        },
    )
    assert conflicting_launch.status_code == 409

    headers = await _student_headers(teacher_client, students[0])
    command = await teacher_client.get("/api/student/labs/command", headers=headers)
    assert command.status_code == 200
    assert command.json()["action"] == "collect_observation"
    assert command.json()["launch_id"] == launch_data["id"]

    report = await teacher_client.post(
        f"/api/student/labs/launches/{launch_data['id']}/observations",
        headers=headers,
        json={"event_type": "simulator_sample", "payload": {"signal": "demo"}},
    )
    assert report.status_code == 202, report.text

    monitor = await teacher_client.get(f"/api/labs/launches/{launch_data['id']}")
    pair = monitor.json()["pairs"][0]
    assert pair["status"] == "monitoring"
    assert pair["stage"] == "observation_received"
    assert pair["observation_count"] == 1
    assert pair["members"][0]["is_online"]

    async with app.state.sessionmaker() as db:
        participant = await db.scalar(
            select(LabParticipant).where(LabParticipant.student_id == students[0]["id"])
        )
        assert participant is not None
        participant.last_seen_at = datetime.now(UTC) - timedelta(seconds=20)
        await db.commit()
    offline_monitor = await teacher_client.get(f"/api/labs/launches/{launch_data['id']}")
    assert offline_monitor.json()["pairs"][0]["status"] == "waiting"
    assert not offline_monitor.json()["pairs"][0]["members"][0]["is_online"]

    stranger_headers = await _student_headers(teacher_client, students[2])
    no_assignment = await teacher_client.get("/api/student/labs/command", headers=stranger_headers)
    assert no_assignment.status_code == 204
    forbidden_report = await teacher_client.post(
        f"/api/student/labs/launches/{launch_data['id']}/observations",
        headers=stranger_headers,
        json={"event_type": "simulator_sample", "payload": {"signal": "forged"}},
    )
    assert forbidden_report.status_code == 404

    close = await teacher_client.post(f"/api/labs/launches/{launch_data['id']}/close")
    assert close.status_code == 200
    no_command = await teacher_client.get("/api/student/labs/command", headers=headers)
    assert no_command.status_code == 204


async def test_lab_launch_rejects_duplicate_or_foreign_group_students(
    teacher_client: AsyncClient, app
) -> None:
    group_id, students = await _make_group(app)
    duplicate = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-200-link-setup",
            "group_id": group_id,
            "pairs": [
                {"student_ids": [students[0]["id"], students[1]["id"]]},
                {"student_ids": [students[1]["id"], students[2]["id"]]},
            ],
        },
    )
    assert duplicate.status_code == 422

    foreign_group = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-200-link-setup",
            "group_id": group_id,
            "pairs": [{"student_ids": [students[0]["id"], 999999]}],
        },
    )
    assert foreign_group.status_code == 400

    unpaired = await teacher_client.get("/api/student/labs/command")
    assert unpaired.status_code == 401
