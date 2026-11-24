"""Файлы методичек на диске обучающегося.

Скачанный файл открывает системная программа, поэтому серверному имени не доверяем: на диск
попадает только очищенное имя, а тип файла — только из белого списка. Иначе `.exe` или `.bat`
с сервера запустился бы по нажатию на методичку.
"""

import re
from pathlib import Path

from PySide6.QtCore import QStandardPaths

ALLOWED_EXTENSIONS = frozenset({"pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "txt"})

_MAX_STEM_LENGTH = 80


def material_file_name(material_id: int, filename: str) -> str:
    """Безопасное имя на диске. ValueError — если такой тип файла открывать нельзя."""
    base = re.split(r"[\\/]", filename)[-1]
    stem, _, extension = base.rpartition(".")
    extension = extension.lower()
    if not stem or extension not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Тип файла «{base}» не поддерживается.")
    stem = re.sub(r"[^\w\- ]+", "_", stem).strip(" _")[:_MAX_STEM_LENGTH].strip(" _")
    # id впереди: разные методички не перезапишут друг друга, а CON или NUL не станут именем.
    return f"{material_id}-{stem or 'material'}.{extension}"


def material_cache_dir() -> Path:
    temp = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation)
    return Path(temp) / "heimdall-materials"


def format_file_size(size_bytes: int) -> str:
    """1288490 → «1,2 МБ»"""
    if size_bytes < 1024:
        return f"{size_bytes} Б"
    if size_bytes < 1024 * 1024:
        return f"{round(size_bytes / 1024)} КБ"
    return f"{size_bytes / (1024 * 1024):.1f}".replace(".", ",") + " МБ"
