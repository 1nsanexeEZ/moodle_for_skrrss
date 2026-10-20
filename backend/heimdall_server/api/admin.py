from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from heimdall_server.api.common import admin_required, get_or_404
from heimdall_server.api.deps import DbSession
from heimdall_server.models.teacher import DEMO_LOGIN, Teacher
from heimdall_server.schemas.auth import AdminUpdate, TeacherOut

router = APIRouter(prefix="/admin", tags=["Администрирование"], dependencies=admin_required)


@router.get("/teachers", response_model=list[TeacherOut])
async def list_teachers(db: DbSession) -> list[Teacher]:
    return list(await db.scalars(select(Teacher).order_by(Teacher.id)))


@router.patch("/teachers/{teacher_id}", response_model=TeacherOut)
async def set_admin(teacher_id: int, body: AdminUpdate, db: DbSession) -> Teacher:
    """Сделать преподавателя администратором или снять права. Последнего админа не снять."""
    teacher = await get_or_404(db, Teacher, teacher_id, "Преподаватель не найден")
    if body.is_admin and teacher.login == DEMO_LOGIN:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Пароль демо-аккаунта известен всем — администратором его делать нельзя",
        )
    if teacher.is_admin and not body.is_admin:
        admins = await db.scalar(select(func.count()).where(Teacher.is_admin))
        if admins == 1:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Это последний администратор: сначала назначьте другого",
            )
    teacher.is_admin = body.is_admin
    await db.commit()
    return teacher
