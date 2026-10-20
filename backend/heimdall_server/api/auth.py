from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import delete, exists, select
from sqlalchemy.exc import IntegrityError

from heimdall_server.api.deps import (
    SESSION_COOKIE,
    AppSettings,
    CurrentSession,
    CurrentTeacher,
    DbSession,
)
from heimdall_server.models import Teacher, TeacherSession
from heimdall_server.schemas.auth import (
    AuthStatus,
    LoginRequest,
    PasswordChange,
    ProfileUpdate,
    RegisterRequest,
    TeacherOut,
)
from heimdall_server.security import (
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Авторизация"])

_SHORT_SESSION = timedelta(hours=12)


async def _start_session(
    db: DbSession,
    teacher: Teacher,
    request: Request,
    response: Response,
    settings: AppSettings,
    remember: bool,
) -> None:
    token = new_token()
    now = datetime.now(UTC)
    ttl = timedelta(days=settings.session_ttl_days) if remember else _SHORT_SESSION
    db.add(
        TeacherSession(
            teacher_id=teacher.id,
            token_hash=hash_token(token),
            expires_at=now + ttl,
            last_seen_at=now,
            user_agent=(request.headers.get("user-agent") or "")[:300] or None,
            ip=request.client.host if request.client else None,
        )
    )
    await db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(ttl.total_seconds()) if remember else None,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
        path="/",
    )


@router.get("/status", response_model=AuthStatus)
async def auth_status(db: DbSession) -> AuthStatus:
    has_teacher = await db.scalar(select(exists().where(Teacher.id.is_not(None))))
    return AuthStatus(setup_required=not has_teacher)


@router.post("/register", response_model=TeacherOut, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> Teacher:
    """Регистрация преподавателя. Аккаунтов может быть несколько, логин уникален."""
    if await db.scalar(select(exists().where(Teacher.login == body.login))):
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот логин уже занят")
    # Первый настоящий аккаунт на сервере — администратор: дальше права раздаёт он.
    # Демо-аккаунт не в счёт: его пароль опубликован, админом он не бывает.
    first = not await db.scalar(select(exists().where(Teacher.is_admin)))
    teacher = Teacher(
        login=body.login,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        is_admin=first,
    )
    db.add(teacher)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот логин уже занят") from None
    await _start_session(db, teacher, request, response, settings, remember=True)
    return teacher


@router.post("/login", response_model=TeacherOut)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> Teacher:
    limiter = request.app.state.login_limiter
    key = request.client.host if request.client else "unknown"
    if retry_after := limiter.retry_after(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Слишком много неудачных попыток. Повторите через {retry_after} с.",
            headers={"Retry-After": str(retry_after)},
        )

    teacher = await db.scalar(select(Teacher).where(Teacher.login == body.login.strip()))
    if not verify_password(teacher.password_hash if teacher else None, body.password):
        limiter.record_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный логин или пароль")
    assert teacher is not None

    limiter.reset(key)
    if password_needs_rehash(teacher.password_hash):
        teacher.password_hash = hash_password(body.password)
    await _start_session(db, teacher, request, response, settings, remember=body.remember)
    return teacher


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(session: CurrentSession, db: DbSession, response: Response) -> None:
    await db.delete(session)
    await db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=TeacherOut)
async def me(teacher: CurrentTeacher) -> Teacher:
    return teacher


@router.patch("/me", response_model=TeacherOut)
async def update_me(body: ProfileUpdate, teacher: CurrentTeacher, db: DbSession) -> Teacher:
    if body.login is not None:
        teacher.login = body.login
    if body.full_name is not None:
        teacher.full_name = body.full_name
    await db.commit()
    return teacher


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: PasswordChange, session: CurrentSession, db: DbSession) -> None:
    """Смена пароля. Все остальные сессии (другие браузеры) завершаются."""
    teacher = session.teacher
    if not verify_password(teacher.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Текущий пароль указан неверно")
    teacher.password_hash = hash_password(body.new_password)
    await db.execute(
        delete(TeacherSession).where(
            TeacherSession.teacher_id == teacher.id, TeacherSession.id != session.id
        )
    )
    await db.commit()
