from pathlib import PurePath

from fastapi import APIRouter, HTTPException, UploadFile, status

from heimdall_server.api.common import teacher_required
from heimdall_server.schemas.students import ParsedStudents, ParseTextRequest, StudentName
from heimdall_server.services import name_parsing

router = APIRouter(prefix="/import", tags=["Импорт студентов"], dependencies=teacher_required)

MAX_FILE_SIZE = 5 * 1024 * 1024


def _to_schema(result: name_parsing.ParseResult) -> ParsedStudents:
    return ParsedStudents(
        students=[StudentName(**name._asdict()) for name in result.names],
        skipped_lines=result.skipped,
    )


@router.post("/parse-text", response_model=ParsedStudents)
async def parse_text(body: ParseTextRequest) -> ParsedStudents:
    """Разбор вставленного списка ФИО (по одному студенту в строке). Ничего не сохраняет."""
    return _to_schema(name_parsing.parse_text(body.text))


@router.post("/parse-file", response_model=ParsedStudents)
async def parse_file(file: UploadFile) -> ParsedStudents:
    """Разбор файла .xlsx, .csv или .txt со списком студентов. Ничего не сохраняет."""
    data = await file.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Файл больше 5 МБ")

    suffix = PurePath(file.filename or "").suffix.lower()
    try:
        if suffix == ".xlsx":
            result = name_parsing.parse_xlsx(data)
        elif suffix == ".csv":
            result = name_parsing.parse_csv(data)
        elif suffix == ".txt":
            result = name_parsing.parse_text(data.decode("utf-8-sig", errors="replace"))
        elif suffix == ".xls":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Старый формат .xls не поддерживается — сохраните файл как .xlsx",
            )
        else:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "Поддерживаются файлы .xlsx, .csv и .txt"
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Не удалось прочитать файл — проверьте его формат"
        ) from exc
    return _to_schema(result)
