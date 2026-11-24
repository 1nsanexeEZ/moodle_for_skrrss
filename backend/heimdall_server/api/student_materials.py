"""Методички в приложении обучающегося: только чтение и только доступные ему дисциплины."""

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import undefer

from heimdall_server.api.deps import DbSession
from heimdall_server.api.student_app import CurrentStudentSession
from heimdall_server.disciplines import Discipline
from heimdall_server.models import Material
from heimdall_server.schemas.materials import StudentMaterialOut
from heimdall_server.services.materials import file_response, student_disciplines

router = APIRouter(prefix="/student", tags=["Приложение студента: методички"])


@router.get("/materials", response_model=list[StudentMaterialOut])
async def list_materials(
    session: CurrentStudentSession, db: DbSession, discipline: Discipline | None = None
) -> list[Material]:
    query = (
        select(Material)
        .where(Material.discipline.in_(student_disciplines(session.student)))
        .order_by(Material.created_at.desc(), Material.id.desc())
    )
    if discipline is not None:
        query = query.where(Material.discipline == discipline)
    return list(await db.scalars(query))


@router.get("/materials/{material_id}/download", response_class=Response)
async def download_material(
    material_id: int, session: CurrentStudentSession, db: DbSession
) -> Response:
    # Дисциплина проверяется в самом запросе: недоступный файл даже не читается из базы,
    # а ответ не отличить от несуществующего id.
    material = await db.scalar(
        select(Material)
        .options(undefer(Material.content))
        .where(
            Material.id == material_id,
            Material.discipline.in_(student_disciplines(session.student)),
        )
    )
    if material is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Методичка не найдена")
    return file_response(material)
