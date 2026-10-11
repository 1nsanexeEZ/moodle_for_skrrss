from typing import Any

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.api.deps import get_current_teacher

# Подключается к роутерам кабинета преподавателя: все их ручки требуют входа.
teacher_required = [Depends(get_current_teacher)]


async def get_or_404[M](db: AsyncSession, model: type[M], obj_id: Any, message: str) -> M:
    obj = await db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, message)
    return obj


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
