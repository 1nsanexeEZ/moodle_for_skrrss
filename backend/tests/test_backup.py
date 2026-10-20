"""Резервная копия: выгрузить всю базу в JSON и загрузить её обратно (на этот или другой сервер)."""

import json

from fastapi import FastAPI
from httpx import AsyncClient

from heimdall_server.models.teacher import DEMO_LOGIN, Teacher
from tests.conftest import TEACHER
from tests.test_labs import _make_group


def upload(data: object) -> dict:
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    return {"file": ("heimdall-backup.json", raw, "application/json")}


async def export(client: AsyncClient) -> dict:
    response = await client.get("/api/backup/export")
    assert response.status_code == 200, response.text
    assert "heimdall-backup-" in response.headers["content-disposition"]
    return response.json()


async def login(client: AsyncClient) -> None:
    credentials = {"login": TEACHER["login"], "password": TEACHER["password"]}
    response = await client.post("/api/auth/login", json=credentials)
    assert response.status_code == 200, response.text


async def test_requires_teacher(client: AsyncClient):
    assert (await client.get("/api/backup/export")).status_code == 401
    assert (await client.post("/api/backup/import", files=upload({}))).status_code == 401


async def test_backup_round_trip_replaces_data_and_keeps_ids_moving(
    app: FastAPI, teacher_client: AsyncClient
):
    group_id, students = await _make_group(app, student_count=3)
    modem = await teacher_client.post(
        "/api/labs/modems", json={"title": "Стол 1", "address": "10.215.17.103"}
    )
    assert modem.status_code == 201
    backup = await export(teacher_client)
    assert backup["format"] == "heimdall-backup"
    assert backup["schema_revision"]
    tables = backup["tables"]
    assert "teacher_sessions" not in tables and "student_app_sessions" not in tables
    assert [t["login"] for t in tables["teacher"]] == [TEACHER["login"]]
    assert tables["teacher"][0]["password_hash"]  # пароль переносится вместе с аккаунтом
    assert {s["id"] for s in tables["students"]} == {s["id"] for s in students}
    assert tables["lab_modems"][0]["address"] == "10.215.17.103"

    # После копии что-то поменяли: группу удалили, завели новую.
    assert (await teacher_client.delete(f"/api/groups/{group_id}")).status_code == 204
    other = await teacher_client.post("/api/groups", json={"name": "999"})
    assert other.status_code == 201

    response = await teacher_client.post("/api/backup/import", files=upload(backup))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["tables"]["students"] == 3 and result["tables"]["teacher"] == 1
    assert result["total_rows"] == sum(len(rows) for rows in tables.values())

    # Сессии сброшены: нужно войти заново — тем же паролем из копии.
    assert (await teacher_client.get("/api/groups")).status_code == 401
    await login(teacher_client)
    groups = (await teacher_client.get("/api/groups")).json()
    assert [group["name"] for group in groups] == ["334"]
    assert groups[0]["id"] == group_id

    # Счётчики id сдвинуты за загруженные строки: новые записи создаются без конфликтов.
    created = await teacher_client.post("/api/groups", json={"name": "335"})
    assert created.status_code == 201, created.text
    assert created.json()["id"] > group_id
    assert (await export(teacher_client))["tables"]["lab_modems"] == tables["lab_modems"]


async def test_bad_files_leave_data_untouched(app: FastAPI, teacher_client: AsyncClient):
    await _make_group(app, student_count=2)
    backup = await export(teacher_client)

    async def rejected(data: object, text: str) -> None:
        response = await teacher_client.post("/api/backup/import", files=upload(data))
        assert response.status_code == 400, response.text
        assert text in response.json()["detail"]

    await rejected(b"not json", "не JSON")
    await rejected({"tables": {}}, "не резервная копия")
    await rejected(backup | {"schema_revision": "0001"}, "другой версии сервера")
    await rejected(backup | {"tables": {**backup["tables"], "secrets": []}}, "secrets")
    await rejected(backup | {"tables": {**backup["tables"], "teacher": []}}, "администратора")
    columns = [{**row, "nickname": "x"} for row in backup["tables"]["students"]]
    await rejected(backup | {"tables": {**backup["tables"], "students": columns}}, "nickname")
    # Студент ссылается на группу, которой нет в копии: база откатывается целиком.
    orphans = [{**row, "group_id": 9999} for row in backup["tables"]["students"]]
    await rejected(backup | {"tables": {**backup["tables"], "students": orphans}}, "не сходятся")

    # Ничего не поменялось, сессия жива.
    assert (await export(teacher_client))["tables"] == backup["tables"]


async def test_only_admin_handles_backup_and_rights(client: AsyncClient, teacher_client):
    """Первый аккаунт — администратор; второй преподаватель копию не видит, пока его не назначат."""
    me = (await teacher_client.get("/api/auth/me")).json()
    assert me["is_admin"] is True
    second = {"login": "second", "full_name": "Петров Пётр", "password": "secret-pass-2"}
    async with AsyncClient(transport=client._transport, base_url="http://testserver") as other:
        response = await other.post("/api/auth/register", json=second)
        assert response.status_code == 201 and response.json()["is_admin"] is False
        assert (await other.get("/api/backup/export")).status_code == 403
        assert (await other.post("/api/backup/import", files=upload({}))).status_code == 403
        assert (await other.get("/api/admin/teachers")).status_code == 403
        other_id = response.json()["id"]

        teachers = (await teacher_client.get("/api/admin/teachers")).json()
        assert [(t["login"], t["is_admin"]) for t in teachers] == [
            ("teacher", True),
            ("second", False),
        ]
        # Последнего администратора не снять: сервер остался бы без него.
        response = await teacher_client.patch(
            f"/api/admin/teachers/{me['id']}", json={"is_admin": False}
        )
        assert response.status_code == 409
        response = await teacher_client.patch(
            f"/api/admin/teachers/{other_id}", json={"is_admin": True}
        )
        assert response.json()["is_admin"] is True
        assert (await other.get("/api/backup/export")).status_code == 200

        # В копии должен быть администратор, иначе после загрузки некому управлять сервером.
        backup = (await other.get("/api/backup/export")).json()
        no_admins = [{**t, "is_admin": False} for t in backup["tables"]["teacher"]]
        response = await other.post(
            "/api/backup/import",
            files=upload(backup | {"tables": {**backup["tables"], "teacher": no_admins}}),
        )
        assert response.status_code == 400 and "администратора" in response.json()["detail"]


async def test_demo_account_is_never_admin(app: FastAPI, client: AsyncClient):
    """Пароль демо-аккаунта опубликован: админом становится первый настоящий аккаунт."""
    async with app.state.sessionmaker() as db:
        db.add(Teacher(login=DEMO_LOGIN, full_name="Демо", password_hash="x"))
        await db.commit()
    response = await client.post("/api/auth/register", json=TEACHER)
    assert response.status_code == 201 and response.json()["is_admin"] is True

    teachers = (await client.get("/api/admin/teachers")).json()
    demo = next(t for t in teachers if t["login"] == DEMO_LOGIN)
    assert demo["is_admin"] is False
    response = await client.patch(f"/api/admin/teachers/{demo['id']}", json={"is_admin": True})
    assert response.status_code == 400

    backup = (await client.get("/api/backup/export")).json()
    rows = [{**t, "is_admin": True} for t in backup["tables"]["teacher"]]
    response = await client.post(
        "/api/backup/import",
        files=upload(backup | {"tables": {**backup["tables"], "teacher": rows}}),
    )
    assert response.status_code == 400 and "демо" in response.json()["detail"]
