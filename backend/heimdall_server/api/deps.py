from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from heimdall_server.config import Settings
from heimdall_server.models import Teacher, TeacherSession
from heimdall_server.security import hash_token

SESSION_COOKIE = "heimdall_session"
# last_seen_at обновляем не чаще раза в N минут, чтобы не писать в БД на каждый запрос.
_LAST_SEEN_RESOLUTION = timedelta(minutes=5)


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


AppSettings = Annotated[Settings, Depends(get_settings_dep)]


def _unauthorized() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется вход в систему")


async def get_current_session(request: Request, db: DbSession) -> TeacherSession:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise _unauthorized()
    now = datetime.now(UTC)
    session = await db.scalar(
        select(TeacherSession)
        .options(joinedload(TeacherSession.teacher))
        .where(TeacherSession.token_hash == hash_token(token), TeacherSession.expires_at > now)
    )
    if session is None:
        raise _unauthorized()
    if now - session.last_seen_at > _LAST_SEEN_RESOLUTION:
        session.last_seen_at = now
        await db.commit()
    return session


CurrentSession = Annotated[TeacherSession, Depends(get_current_session)]


async def get_current_teacher(session: CurrentSession) -> Teacher:
    return session.teacher


CurrentTeacher = Annotated[Teacher, Depends(get_current_teacher)]
