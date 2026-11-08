import json
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError, IntegrityError

from heimdall_server.api.common import admin_required
from heimdall_server.api.deps import DbSession
from heimdall_server.services.backup import BackupError, export_backup, import_backup
from heimdall_server.services.materials import MAX_MATERIALS_TOTAL_SIZE

router = APIRouter(prefix="/backup", tags=["Резервная копия"], dependencies=admin_required)

_MB = 1024 * 1024
# Копия аудитории — сотни студентов и тысячи ответов: десятки мегабайт с большим запасом.
# Сверху — файлы методичек в base64 (+⅓). Сервер не примет их больше общего лимита, поэтому
# копия, которую он сам выгрузил, всегда загрузится обратно.
MAX_BACKUP_SIZE = 200 * _MB + MAX_MATERIALS_TOTAL_SIZE * 4 // 3


class BackupImportOut(BaseModel):
    tables: dict[str, int]  # таблица → сколько строк загружено
    total_rows: int


@router.get(
    "/export",
    responses={200: {"content": {"application/json": {}}, "description": "Файл копии"}},
)
async def export(db: DbSession) -> Response:
    """Вся база одним JSON-файлом (без сессий входа) — для переноса на другой сервер."""
    data = await export_backup(db)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    return Response(
        content=json.dumps(data, ensure_ascii=False, indent=1),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="heimdall-backup-{stamp}.json"'},
    )


@router.post("/import", response_model=BackupImportOut)
async def import_(file: UploadFile, db: DbSession) -> BackupImportOut:
    """Заменить все данные сервера копией. Сессии входа сбрасываются — войдите заново."""
    raw = await file.read(MAX_BACKUP_SIZE + 1)
    if len(raw) > MAX_BACKUP_SIZE:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Файл больше {MAX_BACKUP_SIZE // _MB} МБ"
        )
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Файл не JSON") from error
    try:
        tables = await import_backup(db, data)
    except BackupError as error:
        await db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except (IntegrityError, DBAPIError) as error:
        await db.rollback()
        detail = str(error.orig).splitlines()[0] if error.orig else str(error)
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Данные копии не сходятся: {detail}"
        ) from error
    return BackupImportOut(tables=tables, total_rows=sum(tables.values()))
