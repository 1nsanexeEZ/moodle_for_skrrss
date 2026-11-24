"""Методички: загрузка преподавателем, скачивание обучающимся, файлы в резервной копии."""

import base64
import re
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import event

from heimdall_server.api import materials as materials_api
from heimdall_server.api import student_materials as student_materials_api
from heimdall_server.api.backup import MAX_BACKUP_SIZE
from heimdall_server.models import Material
from heimdall_server.services.materials import (
    MAX_MATERIAL_SIZE,
    MAX_MATERIALS_TOTAL_SIZE,
    clean_filename,
    file_response,
)
from tests.conftest import TEACHER
from tests.test_backup import export, login, upload
from tests.test_labs import _make_group, _student_headers

PDF = b"%PDF-1.7\n\x00\xff binary"


async def _upload(
    client: AsyncClient,
    *,
    filename: str = "manual.pdf",
    content: bytes = PDF,
    title: str = "Методичка",
    discipline: str = "skrs",
    content_type: str = "application/pdf",
    **extra: str,
):
    return await client.post(
        "/api/materials",
        files={"file": (filename, content, content_type)},
        data={"title": title, "discipline": discipline, **extra},
    )


async def _created(client: AsyncClient, **kwargs) -> dict:
    response = await _upload(client, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


@contextmanager
def _statements(app: FastAPI) -> Iterator[list[str]]:
    seen: list[str] = []

    def record(_conn, _cursor, statement, _params, _context, _many) -> None:
        seen.append(statement)

    engine = app.state.engine.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


async def test_teacher_uploads_lists_edits_downloads_and_deletes(teacher_client: AsyncClient):
    created = await _created(teacher_client, title="  РМ № 1  ", description="Для занятия 3")
    assert created["title"] == "РМ № 1"
    assert created["description"] == "Для занятия 3"
    assert created["discipline"] == "skrs"
    assert created["filename"] == "manual.pdf"
    assert created["size_bytes"] == len(PDF)
    assert created["content_type"] == "application/pdf"
    assert created["created_at"]
    assert created["uploaded_by_name"] == TEACHER["full_name"]
    await _created(teacher_client, title="Модемы", discipline="skrrss", filename="uhp.docx")

    everything = (await teacher_client.get("/api/materials")).json()
    assert [item["title"] for item in everything] == ["Модемы", "РМ № 1"]
    radio = await teacher_client.get("/api/materials", params={"discipline": "skrs"})
    assert [item["id"] for item in radio.json()] == [created["id"]]
    unknown = await teacher_client.get("/api/materials", params={"discipline": "x"})
    assert unknown.status_code == 422

    url = f"/api/materials/{created['id']}"
    edited = await teacher_client.patch(url, json={"title": "Новое", "discipline": "skrrss"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["title"] == "Новое" and edited.json()["discipline"] == "skrrss"
    # Описание не прислали — не трогаем; прислали null — очищаем.
    assert edited.json()["description"] == "Для занятия 3"
    cleared = await teacher_client.patch(url, json={"description": None})
    assert cleared.json()["description"] is None
    assert (await teacher_client.patch(url, json={"title": "   "})).status_code == 422

    download = await teacher_client.get(f"{url}/download")
    assert download.status_code == 200
    assert download.content == PDF
    assert download.headers["content-type"] == "application/pdf"

    assert (await teacher_client.delete(url)).status_code == 204
    assert (await teacher_client.get(f"{url}/download")).status_code == 404
    assert (await teacher_client.delete(url)).status_code == 404
    assert (await teacher_client.patch(url, json={"title": "Нет"})).status_code == 404


@pytest.mark.parametrize(
    ("filename", "accepted"),
    [
        ("a.pdf", True),
        ("a.DOC", True),
        ("a.docx", True),
        ("a.ppt", True),
        ("a.pptx", True),
        ("a.xls", True),
        ("a.xlsx", True),
        ("a.txt", True),
        ("a.html", False),
        ("a.exe", False),
        ("a.pdf.exe", False),
        ("a", False),
        (".pdf", False),
    ],
)
async def test_only_allowed_extensions_are_uploaded(
    teacher_client: AsyncClient, filename: str, accepted: bool
):
    response = await _upload(teacher_client, filename=filename)
    if accepted:
        assert response.status_code == 201, response.text
    else:
        assert response.status_code == 400
        assert "Поддерживаются файлы" in response.json()["detail"]


async def test_file_size_limits(teacher_client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    assert MAX_MATERIAL_SIZE == 50 * 1024 * 1024
    empty = await _upload(teacher_client, content=b"")
    assert empty.status_code == 400 and "пустой" in empty.json()["detail"]

    monkeypatch.setattr(materials_api, "MAX_MATERIAL_SIZE", 10)
    assert (await _upload(teacher_client, content=b"x" * 10)).status_code == 201
    too_big = await _upload(teacher_client, content=b"x" * 11)
    assert too_big.status_code == 413
    assert "МБ" in too_big.json()["detail"]
    assert len((await teacher_client.get("/api/materials")).json()) == 1


async def test_total_size_limit_keeps_backup_restorable(
    teacher_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(materials_api, "MAX_MATERIALS_TOTAL_SIZE", 15)
    assert (await _upload(teacher_client, content=b"x" * 10)).status_code == 201
    full = await _upload(teacher_client, content=b"x" * 6)
    assert full.status_code == 413 and "удалите" in full.json()["detail"]
    assert (await _upload(teacher_client, content=b"x" * 5)).status_code == 201


def test_backup_limit_fits_all_materials():
    assert MAX_BACKUP_SIZE > 200 * 1024 * 1024 + MAX_MATERIALS_TOTAL_SIZE * 4 // 3 - 1


async def test_endpoints_require_their_own_login(teacher_client: AsyncClient, client, app):
    created = await _created(teacher_client)
    url = f"/api/materials/{created['id']}"
    _, students = await _make_group(app, student_count=1)
    student = await _student_headers(teacher_client, students[0])
    # Студенческий токен к ручкам преподавателя не подходит (cookie преподавателя убираем).
    client.cookies.clear()

    for headers in ({}, student):
        assert (await client.get("/api/materials", headers=headers)).status_code == 401
        assert (await client.get(f"{url}/download", headers=headers)).status_code == 401
        assert (await client.patch(url, json={}, headers=headers)).status_code == 401
        assert (await client.delete(url, headers=headers)).status_code == 401
        posted = await client.post(
            "/api/materials",
            headers=headers,
            files={"file": ("a.pdf", PDF)},
            data={"title": "Чужая", "discipline": "skrs"},
        )
        assert posted.status_code == 401
    assert (await client.get("/api/student/materials")).status_code == 401
    assert (await client.get(f"/api/student/materials/{created['id']}/download")).status_code == 401


async def test_student_sees_and_downloads_materials(teacher_client: AsyncClient, app):
    radio = await _created(teacher_client, title="Радио", description="Описание")
    modem = await _created(teacher_client, title="Модемы", discipline="skrrss")
    _, students = await _make_group(app, student_count=1)
    headers = await _student_headers(teacher_client, students[0])

    listed = await teacher_client.get("/api/student/materials", headers=headers)
    assert listed.status_code == 200
    # Группы к дисциплинам не привязаны: обучающийся выбирает дисциплину сам.
    assert [item["id"] for item in listed.json()] == [modem["id"], radio["id"]]
    assert "uploaded_by_name" not in listed.json()[0]
    filtered = await teacher_client.get(
        "/api/student/materials", params={"discipline": "skrs"}, headers=headers
    )
    assert [item["id"] for item in filtered.json()] == [radio["id"]]

    download = await teacher_client.get(
        f"/api/student/materials/{radio['id']}/download", headers=headers
    )
    assert download.status_code == 200 and download.content == PDF
    assert download.headers["x-content-type-options"] == "nosniff"
    missing = await teacher_client.get("/api/student/materials/9999/download", headers=headers)
    assert missing.status_code == 404


async def test_student_cannot_reach_a_discipline_closed_to_him(
    teacher_client: AsyncClient, app, monkeypatch: pytest.MonkeyPatch
):
    """Доступ проверяется и в списке, и при скачивании по прямому id."""
    radio = await _created(teacher_client, title="Радио")
    modem = await _created(teacher_client, title="Модемы", discipline="skrrss")
    _, students = await _make_group(app, student_count=1)
    headers = await _student_headers(teacher_client, students[0])
    monkeypatch.setattr(
        student_materials_api, "student_disciplines", lambda _student: frozenset({"skrs"})
    )

    listed = await teacher_client.get("/api/student/materials", headers=headers)
    assert [item["id"] for item in listed.json()] == [radio["id"]]
    asked_directly = await teacher_client.get(
        "/api/student/materials", params={"discipline": "skrrss"}, headers=headers
    )
    assert asked_directly.json() == []

    with _statements(app) as statements:
        closed = await teacher_client.get(
            f"/api/student/materials/{modem['id']}/download", headers=headers
        )
    assert closed.status_code == 404
    assert closed.json()["detail"] == "Методичка не найдена"
    # Закрытая дисциплина отфильтрована самим запросом: файл из базы не читается.
    assert any("materials.discipline IN" in sql for sql in statements)
    opened = await teacher_client.get(
        f"/api/student/materials/{radio['id']}/download", headers=headers
    )
    assert opened.status_code == 200


async def test_lists_do_not_read_file_content(teacher_client: AsyncClient, app):
    await _created(teacher_client)
    _, students = await _make_group(app, student_count=1)
    headers = await _student_headers(teacher_client, students[0])

    with _statements(app) as statements:
        teacher_list = await teacher_client.get("/api/materials")
        student_list = await teacher_client.get("/api/student/materials", headers=headers)

    selects = [sql for sql in statements if "FROM materials" in sql]
    assert len(selects) == 2
    # \b: столбец content_type читать можно, а само содержимое — нет.
    assert not any(re.search(r"materials\.content\b", sql) for sql in selects)
    for response in (teacher_list, student_list):
        assert "content" not in response.json()[0]


async def test_cyrillic_filename_is_rfc5987_encoded(teacher_client: AsyncClient):
    created = await _created(teacher_client, filename="Методичка РМ 1.pdf")
    assert created["filename"] == "Методичка РМ 1.pdf"

    response = await teacher_client.get(f"/api/materials/{created['id']}/download")
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment; ")
    assert 'filename="_________ __ 1.pdf"' in disposition
    assert (
        "filename*=UTF-8''%D0%9C%D0%B5%D1%82%D0%BE%D0%B4%D0%B8%D1%87%D0%BA%D0%B0"
        "%20%D0%A0%D0%9C%201.pdf" in disposition
    )


async def test_client_content_type_is_not_trusted(teacher_client: AsyncClient):
    created = await _created(
        teacher_client, content=b"<script>1</script>", content_type="text/html"
    )
    assert created["content_type"] == "application/pdf"

    response = await teacher_client.get(f"/api/materials/{created['id']}/download")
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("attachment; ")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_header_cannot_be_injected_through_filename():
    # Имя может прийти и из отредактированной резервной копии, минуя очистку при загрузке.
    material = Material(
        filename='a"\r\nX-Evil: 1.pdf', content_type="application/pdf", content=b"x"
    )

    response = file_response(material)

    assert "x-evil" not in response.headers
    disposition = response.headers["content-disposition"]
    assert "\r" not in disposition and "\n" not in disposition
    assert disposition.count('"') == 2
    assert "%0D%0A" in disposition


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("manual.pdf", "manual.pdf"),
        ("..\\..\\windows\\evil.pdf", "evil.pdf"),
        ("../../etc/evil.pdf", "evil.pdf"),
        ("C:\\Users\\Иван\\Методичка.docx", "Методичка.docx"),
        ("a\r\nb.pdf", "ab.pdf"),
        ("a\u202efdp.exe", "afdp.exe"),
        ("  spaced.txt  ", "spaced.txt"),
        (None, ""),
    ],
)
def test_clean_filename(raw: str | None, expected: str):
    assert clean_filename(raw) == expected


def test_long_filename_keeps_its_extension():
    cleaned = clean_filename("я" * 400 + ".pdf")
    assert len(cleaned) == 255 and cleaned.endswith(".pdf")


async def test_backup_round_trip_keeps_file_bytes(teacher_client: AsyncClient, app):
    content = bytes(range(256)) * 16
    created = await _created(teacher_client, content=content, filename="Файл.pdf")
    url = f"/api/materials/{created['id']}"

    backup = await export(teacher_client)
    row = backup["tables"]["materials"][0]
    assert base64.b64decode(row["content"], validate=True) == content

    assert (await teacher_client.delete(url)).status_code == 204
    response = await teacher_client.post("/api/backup/import", files=upload(backup))
    assert response.status_code == 200, response.text
    assert response.json()["tables"]["materials"] == 1

    await login(teacher_client)
    restored = await teacher_client.get(f"{url}/download")
    assert restored.status_code == 200 and restored.content == content
    listed = (await teacher_client.get("/api/materials")).json()
    assert listed[0]["filename"] == "Файл.pdf"
    assert listed[0]["uploaded_by_name"] == TEACHER["full_name"]
    # Счётчик id сдвинут: новые методички создаются без конфликта.
    assert (await _created(teacher_client))["id"] > created["id"]


@pytest.mark.parametrize("bad", ["не base64!", "QUJD*", 123, ["QUJD"]])
async def test_backup_with_broken_file_is_rejected(teacher_client: AsyncClient, bad: object):
    await _created(teacher_client)
    backup = await export(teacher_client)
    rows = [{**row, "content": bad} for row in backup["tables"]["materials"]]

    response = await teacher_client.post(
        "/api/backup/import",
        files=upload(backup | {"tables": {**backup["tables"], "materials": rows}}),
    )

    assert response.status_code == 400
    assert "materials.content" in response.json()["detail"]
    assert (await export(teacher_client))["tables"]["materials"] == backup["tables"]["materials"]


async def test_material_is_bound_to_a_workplace(teacher_client: AsyncClient):
    created = await _created(teacher_client, discipline="skrrss", lab_key="rm3")
    assert created["lab_key"] == "rm3"

    # Только РМ из каталога и той же дисциплины.
    unknown = await _upload(teacher_client, discipline="skrrss", lab_key="rm9")
    assert unknown.status_code == 400
    other = await _upload(teacher_client, discipline="skrs", lab_key="rm3")
    assert other.status_code == 400

    moved = await teacher_client.patch(f"/api/materials/{created['id']}", json={"lab_key": "rm2"})
    assert moved.json()["lab_key"] == "rm2"
    common = await teacher_client.patch(f"/api/materials/{created['id']}", json={"lab_key": None})
    assert common.json()["lab_key"] is None
    # Поле не передано — привязка не меняется.
    await teacher_client.patch(f"/api/materials/{created['id']}", json={"lab_key": "rm2"})
    kept = await teacher_client.patch(f"/api/materials/{created['id']}", json={"title": "Новое"})
    assert kept.json()["lab_key"] == "rm2"
    # Другая дисциплина — РМ СКРРСС к методичке больше не относится.
    moved_away = await teacher_client.patch(
        f"/api/materials/{created['id']}", json={"discipline": "skrs"}
    )
    assert moved_away.json()["lab_key"] is None
