from httpx import AsyncClient
from sqlalchemy import select

from heimdall_server.models import Grade, Group, Student, StudentAppSession


async def test_student_session_is_separate_from_teacher_auth(client: AsyncClient, app) -> None:
    async with app.state.sessionmaker() as db:
        group = Group(name="333")
        db.add(group)
        await db.flush()
        student = Student(
            group_id=group.id,
            last_name="Иванов",
            first_name="Иван",
            middle_name="Иванович",
            code="ABCD",
        )
        db.add(student)
        await db.flush()
        db.add(Grade(student_id=student.id, value=5, title="Лабораторная №1"))
        await db.commit()

    health = await client.get("/api/health")
    assert health.status_code == 200

    invalid = await client.post(
        "/api/student/session",
        json={"group_name": "333", "full_name": "Иванов Иван Иванович", "code": "NOPE"},
    )
    assert invalid.status_code == 401

    login = await client.post(
        "/api/student/session",
        json={"group_name": "333", "full_name": "иванов  Иван Иванович", "code": "ABCD"},
    )
    assert login.status_code == 200, login.text
    response = login.json()
    assert response["full_name"] == "Иванов Иван Иванович"
    assert response["group_name"] == "333"
    assert "code" not in response

    headers = {"Authorization": f"Bearer {response['access_token']}"}
    me = await client.get("/api/student/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Иванов Иван Иванович"

    grades = await client.get("/api/student/grades", headers=headers)
    assert grades.status_code == 200
    assert [(grade["value"], grade["title"]) for grade in grades.json()] == [(5, "Лабораторная №1")]

    # Student tokens cannot access teacher-only endpoints.
    assert (await client.get("/api/groups", headers=headers)).status_code == 401
    async with app.state.sessionmaker() as db:
        session = await db.scalar(select(StudentAppSession))
        assert session is not None
        assert session.token_hash != response["access_token"]

    assert (await client.delete("/api/student/session", headers=headers)).status_code == 204
    assert (await client.get("/api/student/me", headers=headers)).status_code == 401
