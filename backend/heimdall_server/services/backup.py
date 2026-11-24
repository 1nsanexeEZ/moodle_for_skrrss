"""Резервная копия всего сервера одним JSON-файлом: выгрузить и загрузить на этот или другой сервер.

В копии — все таблицы базы: преподаватели (с хешами паролей), группы, студенты, оценки, тесты,
попытки, модемы, лабораторные и методички с файлами (в base64). Сессии входа не копируются: их
токены привязаны к браузерам и приложениям, после загрузки все входят заново.

Загрузка заменяет данные целиком (это восстановление, а не слияние): в одной транзакции таблицы
очищаются и заполняются из файла, счётчики id выставляются по максимальному id. Если файл
не подходит, база не меняется. Копия загружается только на сервер с той же версией схемы
(ревизия Alembic): иначе столбцы могли разойтись.
"""

import base64
import binascii
import datetime as dt
from typing import Any

from sqlalchemy import DateTime, LargeBinary, Table, delete, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server import __version__
from heimdall_server.models import Base
from heimdall_server.models.teacher import DEMO_LOGIN

FORMAT = "heimdall-backup"
FORMAT_VERSION = 1
# Сессии входа — токены конкретных браузеров и приложений, сеть обучающихся — снимки, которые
# приложения присылают раз в минуту: переносить их незачем.
SKIPPED_TABLES = frozenset({"teacher_sessions", "student_app_sessions", "student_netinfo"})


class BackupError(ValueError):
    """Файл копии не подходит: сообщение показывается преподавателю."""


def _tables() -> list[Table]:
    """Таблицы в порядке зависимостей: сначала те, на которые ссылаются."""
    return list(Base.metadata.sorted_tables)


def _encode(value: Any) -> Any:
    if isinstance(value, dt.datetime | dt.date):
        return value.isoformat()
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    return value


def _decode(table: Table, row: dict[str, Any]) -> dict[str, Any]:
    decoded: dict[str, Any] = {}
    for name, value in row.items():
        column = table.columns.get(name)
        if column is None:
            raise BackupError(f"В таблице «{table.name}» нет столбца «{name}»")
        if value is not None and isinstance(column.type, DateTime):
            if not isinstance(value, str):
                raise BackupError(f"«{table.name}.{name}»: ожидалась дата, а не {value!r}")
            try:
                value = dt.datetime.fromisoformat(value)
            except ValueError as error:
                raise BackupError(f"«{table.name}.{name}»: неверная дата {value!r}") from error
        if value is not None and isinstance(column.type, LargeBinary):
            # Значение в сообщение не подставляем: это могут быть мегабайты.
            if not isinstance(value, str):
                raise BackupError(f"«{table.name}.{name}»: ожидалась строка base64")
            try:
                value = base64.b64decode(value, validate=True)
            except (binascii.Error, ValueError) as error:
                raise BackupError(f"«{table.name}.{name}»: неверный base64") from error
        decoded[name] = value
    return decoded


async def schema_revision(db: AsyncSession) -> str | None:
    return await db.scalar(text("SELECT version_num FROM alembic_version"))


async def export_backup(db: AsyncSession) -> dict[str, Any]:
    tables: dict[str, list[dict[str, Any]]] = {}
    for table in _tables():
        if table.name in SKIPPED_TABLES:
            continue
        rows = await db.execute(select(table).order_by(*table.primary_key.columns))
        tables[table.name] = [
            {key: _encode(value) for key, value in row._mapping.items()} for row in rows
        ]
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "app_version": __version__,
        "schema_revision": await schema_revision(db),
        "exported_at": dt.datetime.now(dt.UTC).isoformat(),
        "tables": tables,
    }


def summarize(tables: dict[str, list[Any]]) -> dict[str, int]:
    return {name: len(rows) for name, rows in tables.items()}


async def import_backup(db: AsyncSession, data: Any) -> dict[str, int]:
    """Заменить все данные копией. Возвращает, сколько строк загружено в каждую таблицу."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise BackupError("Это не резервная копия Heimdall")
    if data.get("format_version") != FORMAT_VERSION:
        raise BackupError(f"Версия файла копии {data.get('format_version')} не поддерживается")
    revision = await schema_revision(db)
    if data.get("schema_revision") != revision:
        raise BackupError(
            f"Копия сделана на другой версии сервера (схема {data.get('schema_revision')}, "
            f"здесь {revision}). Обновите оба сервера до одной версии."
        )
    raw_tables = data.get("tables")
    if not isinstance(raw_tables, dict):
        raise BackupError("В файле нет таблиц")
    known = {table.name: table for table in _tables()}
    unknown = set(raw_tables) - set(known)
    if unknown:
        raise BackupError(f"Неизвестные таблицы: {', '.join(sorted(unknown))}")

    # Сначала разбираем всё: при ошибке в файле база не трогается.
    rows_by_table: dict[str, list[dict[str, Any]]] = {}
    for name, rows in raw_tables.items():
        if name in SKIPPED_TABLES:
            continue
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise BackupError(f"Таблица «{name}»: ожидался список строк")
        rows_by_table[name] = [_decode(known[name], row) for row in rows]
    teachers = rows_by_table.get("teacher", [])
    if any(row.get("is_admin") and row.get("login") == DEMO_LOGIN for row in teachers):
        raise BackupError("В копии демо-аккаунт — администратор: его пароль известен всем")
    if not any(row.get("is_admin") for row in teachers):
        raise BackupError(
            "В копии нет администратора — после загрузки некому было бы управлять сервером"
        )

    tables = _tables()
    for table in reversed(tables):
        await db.execute(delete(table))
    for table in tables:
        rows = rows_by_table.get(table.name)
        if rows:
            await db.execute(insert(table), rows)
    for table in tables:
        if "id" in table.columns and table.columns["id"].autoincrement is not False:
            # После вставки с явными id счётчик стоит на старом месте — двигаем к максимуму.
            await db.execute(
                text(
                    f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                    f"COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table.name}"
                )
            )
    await db.commit()
    return summarize(rows_by_table)
