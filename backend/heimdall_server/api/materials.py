from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import undefer

from heimdall_server.api.common import get_or_404, teacher_required
from heimdall_server.api.deps import CurrentTeacher, DbSession
from heimdall_server.disciplines import Discipline
from heimdall_server.models import Material
from heimdall_server.schemas.materials import (
    MaterialDescription,
    MaterialOut,
    MaterialTitle,
    MaterialUpdate,
)
from heimdall_server.services.lab_catalog import LABS_BY_KEY
from heimdall_server.services.materials import (
    ALLOWED_TYPES,
    MAX_MATERIAL_SIZE,
    MAX_MATERIALS_TOTAL_SIZE,
    clean_filename,
    file_response,
)

router = APIRouter(prefix="/materials", tags=["Методички"], dependencies=teacher_required)

NOT_FOUND = "Методичка не найдена"
_MB = 1024 * 1024
_ALLOWED_TEXT = ", ".join(suffix.removeprefix(".") for suffix in ALLOWED_TYPES)


def _checked_lab_key(lab_key: str | None, discipline: str) -> str | None:
    """Рабочее место методички: только из каталога и той же дисциплины."""
    if not lab_key:
        return None
    lab = LABS_BY_KEY.get(lab_key)
    if lab is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нет такого рабочего места")
    if lab.discipline != discipline:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Рабочее место относится к другой дисциплине"
        )
    return lab_key


@router.get("", response_model=list[MaterialOut])
async def list_materials(db: DbSession, discipline: Discipline | None = None) -> list[Material]:
    query = select(Material).order_by(Material.created_at.desc(), Material.id.desc())
    if discipline is not None:
        query = query.where(Material.discipline == discipline)
    return list(await db.scalars(query))


@router.post("", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
async def upload_material(
    file: UploadFile,
    title: Annotated[MaterialTitle, Form()],
    discipline: Annotated[Discipline, Form()],
    teacher: CurrentTeacher,
    db: DbSession,
    description: Annotated[MaterialDescription | None, Form()] = None,
    lab_key: Annotated[str | None, Form()] = None,
) -> Material:
    """Загрузить файл методички (multipart): pdf, doc, docx, ppt, pptx, xls, xlsx, txt до 50 МБ."""
    filename = clean_filename(file.filename)
    content_type = ALLOWED_TYPES.get(PurePath(filename).suffix.lower())
    if content_type is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Поддерживаются файлы: {_ALLOWED_TEXT}")
    data = await file.read(MAX_MATERIAL_SIZE + 1)
    if len(data) > MAX_MATERIAL_SIZE:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Файл больше {MAX_MATERIAL_SIZE // _MB} МБ"
        )
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Файл пустой")
    lab_key = _checked_lab_key(lab_key, discipline)

    # Блокировка до конца транзакции: две одновременные загрузки не обойдут общий лимит.
    await db.execute(text("LOCK TABLE materials IN SHARE ROW EXCLUSIVE MODE"))
    total = await db.scalar(select(func.coalesce(func.sum(Material.size_bytes), 0)))
    if total + len(data) > MAX_MATERIALS_TOTAL_SIZE:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            "На сервере закончилось место для методичек "
            f"(всего до {MAX_MATERIALS_TOTAL_SIZE // _MB} МБ) — удалите ненужные",
        )

    material = Material(
        title=title,
        discipline=discipline,
        description=description or None,
        lab_key=lab_key,
        filename=filename,
        content_type=content_type,
        size_bytes=len(data),
        content=data,
        uploaded_by=teacher,
    )
    db.add(material)
    await db.commit()
    return material


@router.patch("/{material_id}", response_model=MaterialOut)
async def update_material(material_id: int, body: MaterialUpdate, db: DbSession) -> Material:
    material = await get_or_404(db, Material, material_id, NOT_FOUND)
    if body.title is not None:
        material.title = body.title
    if body.discipline is not None:
        material.discipline = body.discipline
    if "description" in body.model_fields_set:
        material.description = body.description or None
    if "lab_key" in body.model_fields_set:
        material.lab_key = _checked_lab_key(body.lab_key, material.discipline)
    elif body.discipline is not None and material.lab_key:
        # Дисциплина сменилась: рабочее место другой дисциплины к методичке больше не относится.
        lab = LABS_BY_KEY.get(material.lab_key)
        if lab is None or lab.discipline != material.discipline:
            material.lab_key = None
    await db.commit()
    return material


@router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material(material_id: int, db: DbSession) -> None:
    await db.delete(await get_or_404(db, Material, material_id, NOT_FOUND))
    await db.commit()


@router.get("/{material_id}/download", response_class=Response)
async def download_material(material_id: int, db: DbSession) -> Response:
    material = await db.scalar(
        select(Material).options(undefer(Material.content)).where(Material.id == material_id)
    )
    if material is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return file_response(material)
