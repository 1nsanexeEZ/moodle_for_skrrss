from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from heimdall_server.api.deps import DbSession
from heimdall_server.models import Grade, Group, Student, StudentAppSession
from heimdall_server.schemas.student_app import (
    StudentProfileOut,
    StudentSessionCreate,
    StudentSessionOut,
)
from heimdall_server.schemas.students import GradeOut
from heimdall_server.security import hash_token, new_token
from heimdall_server.services.codes import normalize_code

router = APIRouter(prefix="/student", tags=["Приложение студента"])
_SESSION_TTL = timedelta(hours=12)
_LAST_SEEN_RESOLUTION = timedelta(minutes=5)


async def get_current_student_session(request: Request, db: DbSession) -> StudentAppSession:
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется вход студента")

    now = datetime.now(UTC)
    session = await db.scalar(
        select(StudentAppSession)
        .options(joinedload(StudentAppSession.student).joinedload(Student.group))
        .where(
            StudentAppSession.token_hash == hash_token(token),
            StudentAppSession.expires_at > now,
        )
    )
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Сессия студента истекла")
    if now - session.last_seen_at > _LAST_SEEN_RESOLUTION:
        session.last_seen_at = now
        await db.commit()
    return session


CurrentStudentSession = Annotated[StudentAppSession, Depends(get_current_student_session)]


@router.post("/session", response_model=StudentSessionOut)
async def create_student_session(
    body: StudentSessionCreate, request: Request, db: DbSession
) -> StudentSessionOut:
    limiter = request.app.state.student_login_limiter
    key = request.client.host if request.client else "unknown"
    if retry_after := limiter.retry_after(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Слишком много попыток входа. Повторите через {retry_after} с.",
            headers={"Retry-After": str(retry_after)},
        )

    group = await db.scalar(select(Group).where(Group.name == body.group_name))
    student = None
    if group is not None:
        full_name = func.concat_ws(" ", Student.last_name, Student.first_name, Student.middle_name)
        student = await db.scalar(
            select(Student).where(
                Student.group_id == group.id,
                func.lower(full_name) == " ".join(body.full_name.split()).casefold(),
            )
        )
        if student is not None and normalize_code(body.code) != student.code:
            student = None

    if group is None or student is None:
        limiter.record_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверная группа, ФИО или код доступа")

    limiter.reset(key)
    now = datetime.now(UTC)
    token = new_token()
    db.add(
        StudentAppSession(
            student_id=student.id,
            token_hash=hash_token(token),
            expires_at=now + _SESSION_TTL,
            last_seen_at=now,
        )
    )
    await db.commit()
    return StudentSessionOut(
        access_token=token,
        expires_at=now + _SESSION_TTL,
        student_id=student.id,
        group_id=group.id,
        group_name=group.name,
        full_name=" ".join(
            part for part in (student.last_name, student.first_name, student.middle_name) if part
        ),
    )


@router.get("/me", response_model=StudentProfileOut)
async def current_student(session: CurrentStudentSession) -> StudentProfileOut:
    student = session.student
    return StudentProfileOut(
        id=student.id,
        group_id=student.group_id,
        group_name=student.group.name,
        full_name=student.full_name,
    )


@router.get("/grades", response_model=list[GradeOut])
async def student_grades(session: CurrentStudentSession, db: DbSession) -> list[Grade]:
    grades = await db.scalars(
        select(Grade)
        .where(Grade.student_id == session.student_id)
        .order_by(Grade.created_at.desc(), Grade.id.desc())
    )
    return list(grades)


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student_session(session: CurrentStudentSession, db: DbSession) -> None:
    await db.delete(session)
    await db.commit()
