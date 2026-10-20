from typing import Any

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.api.deps import get_current_teacher
from heimdall_server.models import Teacher

# Подключается к роутерам кабинета преподавателя: все их ручки требуют входа.
teacher_required = [Depends(get_current_teacher)]


async def _require_admin(teacher: Teacher = Depends(get_current_teacher)) -> Teacher:
    if not teacher.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Доступно только администратору")
    return teacher


# Резервная копия и права преподавателей — только администратору.
admin_required = [Depends(_require_admin)]


async def get_or_404[M](db: AsyncSession, model: type[M], obj_id: Any, message: str) -> M:
    obj = await db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, message)
    return obj


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
