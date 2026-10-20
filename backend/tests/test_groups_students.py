import io

from httpx import AsyncClient
from openpyxl import Workbook
from sqlalchemy import literal_column, select, text

from heimdall_server.services.codes import CODE_ALPHABET
from heimdall_server.services.students import alphabetical


async def _group(client: AsyncClient, name: str = "333") -> dict:
    response = await client.post("/api/groups", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


async def _student(client: AsyncClient, group_id: int, **name: str) -> dict:
    payload = {"last_name": "Иванов", "first_name": "Иван", **name}
    response = await client.post(f"/api/groups/{group_id}/students", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def test_requires_login(client: AsyncClient) -> None:
    assert (await client.get("/api/groups")).status_code == 401
    assert (await client.get("/api/students")).status_code == 401
    assert (await client.post("/api/import/parse-text", json={"text": ""})).status_code == 401


async def test_group_crud(teacher_client: AsyncClient) -> None:
    group = await _group(teacher_client, " 333 ")
    assert group["name"] == "333"
    assert (await teacher_client.post("/api/groups", json={"name": "333"})).status_code == 409

    other = await _group(teacher_client, "334")
    renamed = await teacher_client.patch(f"/api/groups/{other['id']}", json={"name": "335"})
    assert renamed.json()["name"] == "335"
    conflict = await teacher_client.patch(f"/api/groups/{other['id']}", json={"name": "333"})
    assert conflict.status_code == 409

    await _student(teacher_client, group["id"])
    groups = (await teacher_client.get("/api/groups")).json()
    assert [(g["name"], g["student_count"]) for g in groups] == [("333", 1), ("335", 0)]

    assert (await teacher_client.delete(f"/api/groups/{group['id']}")).status_code == 204
    assert (await teacher_client.get(f"/api/groups/{group['id']}")).status_code == 404
    assert (await teacher_client.get("/api/students")).json() == []


async def test_student_gets_unique_code(teacher_client: AsyncClient) -> None:
    group = await _group(teacher_client)
    first = await _student(teacher_client, group["id"], middle_name="Иванович")
    second = await _student(teacher_client, group["id"], last_name="Петров", middle_name="")

    assert first["full_name"] == "Иванов Иван Иванович"
    assert first["short_name"] == "Иванов И.И."
    assert second["middle_name"] is None
    for student in (first, second):
        assert len(student["code"]) == 4
        assert set(student["code"]) <= set(CODE_ALPHABET)
    assert first["code"] != second["code"]

    regenerated = await teacher_client.post(f"/api/students/{first['id']}/regenerate-code")
    assert regenerated.status_code == 200
    assert regenerated.json()["code"] != first["code"]


async def test_bulk_create_skips_duplicates(teacher_client: AsyncClient) -> None:
    group = await _group(teacher_client)
    await _student(teacher_client, group["id"])

    parsed = await teacher_client.post(
        "/api/import/parse-text",
        json={"text": "1. иванов иван\n2. Петров Пётр Петрович\n3. Петров Пётр Петрович\nмусор"},
    )
    body = parsed.json()
    assert body["skipped_lines"] == ["мусор"]
    assert len(body["students"]) == 3

    result = await teacher_client.post(
        f"/api/groups/{group['id']}/students/bulk", json={"students": body["students"]}
    )
    assert result.status_code == 200
    data = result.json()
    assert [s["full_name"] for s in data["created"]] == ["Петров Пётр Петрович"]
    assert len(data["skipped"]) == 2

    students = (await teacher_client.get(f"/api/groups/{group['id']}/students")).json()
    assert [s["last_name"] for s in students] == ["Иванов", "Петров"]
    codes = {s["code"] for s in students}
    assert len(codes) == 2

    regenerated = (await teacher_client.post(f"/api/groups/{group['id']}/regenerate-codes")).json()
    new_codes = {s["code"] for s in regenerated}
    assert len(new_codes) == 2
    assert new_codes != codes


async def test_parse_file(teacher_client: AsyncClient) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["Фамилия", "Имя", "Отчество"])
    ws.append(["Иванов", "Иван", "Иванович"])
    buf = io.BytesIO()
    wb.save(buf)

    response = await teacher_client.post(
        "/api/import/parse-file", files={"file": ("list.xlsx", buf.getvalue())}
    )
    assert response.status_code == 200
    assert response.json()["students"] == [
        {"last_name": "Иванов", "first_name": "Иван", "middle_name": "Иванович"}
    ]

    old = await teacher_client.post("/api/import/parse-file", files={"file": ("a.xls", b"x")})
    assert old.status_code == 400
    broken = await teacher_client.post("/api/import/parse-file", files={"file": ("a.xlsx", b"x")})
    assert broken.status_code == 400


async def test_update_and_move_student(teacher_client: AsyncClient) -> None:
    group = await _group(teacher_client)
    other = await _group(teacher_client, "334")
    student = await _student(teacher_client, group["id"], middle_name="Иванович")

    response = await teacher_client.patch(
        f"/api/students/{student['id']}", json={"group_id": other["id"], "middle_name": None}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["group"] == {"id": other["id"], "name": "334"}
    assert data["middle_name"] is None

    keep = await teacher_client.patch(f"/api/students/{student['id']}", json={"first_name": "Ян"})
    assert keep.json()["full_name"] == "Иванов Ян"

    missing = await teacher_client.patch(f"/api/students/{student['id']}", json={"group_id": 999})
    assert missing.status_code == 404


async def test_search_students(teacher_client: AsyncClient) -> None:
    group = await _group(teacher_client)
    await _student(teacher_client, group["id"])
    await _student(teacher_client, group["id"], last_name="Петрова", first_name="Анна")

    found = (await teacher_client.get("/api/students", params={"search": "петр"})).json()
    assert [s["full_name"] for s in found] == ["Петрова Анна"]
    assert found[0]["group"]["name"] == "333"
    assert len((await teacher_client.get("/api/students", params={"search": "%"})).json()) == 0


async def test_students_sorted_by_russian_alphabet(teacher_client: AsyncClient) -> None:
    # В кластере с --locale=C «Ё» (U+0401) шла бы раньше «А», а строчная «ё» — после «я».
    group = await _group(teacher_client)
    for last_name in ["Жуков", "Ёлкин", "Алексеев"]:
        await _student(teacher_client, group["id"], last_name=last_name)
    expected = ["Алексеев", "Ёлкин", "Жуков"]

    labs = (await teacher_client.get(f"/api/labs/groups/{group['id']}/students")).json()
    assert [s["full_name"].split()[0] for s in labs] == expected
    roster = (await teacher_client.get(f"/api/groups/{group['id']}/students")).json()
    assert [s["last_name"] for s in roster] == expected
    found = (await teacher_client.get("/api/students", params={"limit": 2})).json()
    assert [s["last_name"] for s in found] == expected[:2]


async def test_alphabetical_key_merges_yo_with_ye(app) -> None:
    names = ["ёжиков", "Жуков", "Ершов", "Ёлкин", "Егоров", "Алексеев", "яковлев", "Яшин"]
    values = select(literal_column("name")).select_from(
        text("(VALUES " + ", ".join(f"('{name}')" for name in names) + ") AS v(name)")
    )
    query = values.order_by(alphabetical(literal_column("name")))
    async with app.state.sessionmaker() as db:
        ordered = list(await db.scalars(query))
    assert ordered == ["Алексеев", "Егоров", "ёжиков", "Ёлкин", "Ершов", "Жуков", "яковлев", "Яшин"]


async def test_grades(teacher_client: AsyncClient) -> None:
    group = await _group(teacher_client)
    student = await _student(teacher_client, group["id"])
    url = f"/api/students/{student['id']}/grades"

    assert (await teacher_client.post(url, json={"value": 6, "title": "Тест"})).status_code == 422
    assert (await teacher_client.post(url, json={"value": 1, "title": "Тест"})).status_code == 422

    five = (await teacher_client.post(url, json={"value": 5, "title": "Лаба 1"})).json()
    four = (await teacher_client.post(url, json={"value": 4, "title": "Лаба 2"})).json()
    assert five["source_type"] == "manual"

    grades = (await teacher_client.get(url)).json()
    assert [g["id"] for g in grades] == [four["id"], five["id"]]

    students = (await teacher_client.get(f"/api/groups/{group['id']}/students")).json()
    assert students[0]["grades_count"] == 2
    assert students[0]["average_grade"] == 4.5

    updated = await teacher_client.patch(
        f"/api/grades/{four['id']}", json={"value": 3, "comment": "пересдача"}
    )
    assert updated.json()["value"] == 3
    assert updated.json()["comment"] == "пересдача"

    assert (await teacher_client.delete(f"/api/grades/{five['id']}")).status_code == 204
    assert len((await teacher_client.get(url)).json()) == 1


async def test_dashboard_summary(teacher_client: AsyncClient) -> None:
    empty = (await teacher_client.get("/api/dashboard/summary")).json()
    assert empty == {
        "groups": 0,
        "students": 0,
        "grades": 0,
        "average_grade": None,
        "recent_grades": [],
    }

    group = await _group(teacher_client)
    student = await _student(teacher_client, group["id"], middle_name="Иванович")
    url = f"/api/students/{student['id']}/grades"
    await teacher_client.post(url, json={"value": 5, "title": "Лаба 1"})
    await teacher_client.post(url, json={"value": 3, "title": "Лаба 2"})

    data = (await teacher_client.get("/api/dashboard/summary")).json()
    assert (data["groups"], data["students"], data["grades"]) == (1, 1, 2)
    assert data["average_grade"] == 4.0
    assert data["recent_grades"][0]["title"] == "Лаба 2"
    assert data["recent_grades"][0]["student_name"] == "Иванов И.И."
    assert data["recent_grades"][0]["group_name"] == "333"
