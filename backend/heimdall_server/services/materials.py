"""Правила для файлов методичек: что можно загрузить и как отдавать."""

from pathlib import PurePath
from typing import get_args
from urllib.parse import quote

from fastapi import Response

from heimdall_server.disciplines import Discipline
from heimdall_server.models import Material, Student

MAX_MATERIAL_SIZE = 50 * 1024 * 1024
# Сумма всех файлов. От неё считается лимит файла резервной копии (api/backup.py): копия
# держится в памяти целиком и должна загружаться обратно.
MAX_MATERIALS_TOTAL_SIZE = 500 * 1024 * 1024

# Расширение → MIME-тип. Тип определяем сами: заголовок из запроса подделывается легко.
ALLOWED_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
}

_MAX_FILENAME_LENGTH = 255


def clean_filename(raw: str | None) -> str:
    """Имя файла без пути и управляющих символов (в том числе переводов строк)."""
    name = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(char for char in name if char.isprintable()).strip()
    if len(name) > _MAX_FILENAME_LENGTH:
        suffix = PurePath(name).suffix
        name = name[: _MAX_FILENAME_LENGTH - len(suffix)] + suffix
    return name


def student_disciplines(student: Student) -> frozenset[str]:
    """Дисциплины, методички которых доступны обучающемуся.

    Группы к дисциплинам не привязаны (docs/disciplines.md): обучающийся сам выбирает дисциплину
    после входа, поэтому сейчас открыты обе. Если привязка появится, менять нужно только здесь:
    список и скачивание обучающегося проверяют доступ через эту функцию.
    """
    return frozenset(get_args(Discipline))


def file_response(material: Material) -> Response:
    """Файл на скачивание. Содержимое должно быть загружено запросом с `undefer`."""
    # Имя могло прийти и из резервной копии, поэтому заголовок собираем только из безопасного.
    fallback = "".join(
        char if char.isascii() and (char.isalnum() or char in "._- ") else "_"
        for char in material.filename
    )
    disposition = (
        f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(material.filename, safe='')}"
    )
    return Response(
        content=material.content,
        media_type=material.content_type,
        headers={
            "Content-Disposition": disposition,
            # Браузер не должен угадывать тип и исполнять файл как HTML.
            "X-Content-Type-Options": "nosniff",
        },
    )
