from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import selectinload

from heimdall_server.api.common import get_or_404, teacher_required
from heimdall_server.api.deps import DbSession
from heimdall_server.disciplines import Discipline
from heimdall_server.models import (
    Attempt,
    Group,
    Question,
    QuestionOption,
    Student,
    Test,
    TestSession,
)
from heimdall_server.schemas.tests import (
    AddTime,
    AttemptBrief,
    QuestionIn,
    TestCreate,
    TestCreateIn,
    TestImportedItem,
    TestListItem,
    TestOut,
    TestsBulkDelete,
    TestSessionCreate,
    TestSessionMonitor,
    TestSessionOut,
    TestsImportOut,
    TestUpdate,
)
from heimdall_server.services.attempts import close_test_session, finalize_attempt, is_expired
from heimdall_server.services.test_import import (
    ImportDataError,
    ImportFileError,
    parse_tests_file,
)

router = APIRouter(prefix="/tests", tags=["Тесты"], dependencies=teacher_required)

TEST_NOT_FOUND = "Тест не найден"
SESSION_NOT_FOUND = "Запуск теста не найден"

MAX_IMPORT_SIZE = 5 * 1024 * 1024


def _build_questions(questions: list[QuestionIn]) -> list[Question]:
    result: list[Question] = []
    for position, q in enumerate(questions):
        options = [
            QuestionOption(position=i, text=o.text, is_correct=o.is_correct)
            for i, o in enumerate(q.options)
        ]
        result.append(
            Question(
                position=position,
                type=q.type,
                text=q.text,
                points=q.points,
                options=options,
                accepted_answers=q.accepted_answers or None,
                number_value=q.number_value,
                tolerance=q.tolerance,
                tolerance_mode=q.tolerance_mode,
            )
        )
    return result


def _build_test(body: TestCreate) -> Test:
    return Test(
        title=body.title,
        discipline=body.discipline,
        lab_key=body.lab_key,
        description=body.description,
        time_limit_sec=body.time_limit_sec,
        shuffle_questions=body.shuffle_questions,
        shuffle_options=body.shuffle_options,
        questions_per_attempt=body.questions_per_attempt,
        show_result_to_student=body.show_result_to_student,
        pass_thresholds=body.thresholds.to_db(),
        questions=_build_questions(body.questions),
    )


async def _load_test(db: DbSession, test_id: int) -> Test:
    test = await db.scalar(
        select(Test)
        .options(selectinload(Test.questions).selectinload(Question.options))
        .where(Test.id == test_id)
    )
    if test is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, TEST_NOT_FOUND)
    return test


# --- CRUD тестов ---


@router.get("", response_model=list[TestListItem])
async def list_tests(db: DbSession, discipline: Discipline | None = None) -> list[TestListItem]:
    counts = (
        select(Question.test_id, func.count(Question.id).label("cnt"))
        .group_by(Question.test_id)
        .subquery()
    )
    query = (
        select(Test, func.coalesce(counts.c.cnt, 0))
        .outerjoin(counts, counts.c.test_id == Test.id)
        .order_by(Test.created_at.desc(), Test.id.desc())
    )
    if discipline is not None:
        query = query.where(Test.discipline == discipline)
    rows = await db.execute(query)
    return [
        TestListItem(
            id=t.id,
            title=t.title,
            status=t.status,  # type: ignore[arg-type]
            discipline=t.discipline,  # type: ignore[arg-type]
            lab_key=t.lab_key,  # type: ignore[arg-type]
            question_count=cnt,
            time_limit_sec=t.time_limit_sec,
            created_at=t.created_at,
        )
        for t, cnt in rows.all()
    ]


@router.post("", response_model=TestOut, status_code=status.HTTP_201_CREATED)
async def create_test(body: TestCreateIn, db: DbSession) -> TestOut:
    test = _build_test(body)
    test.status = body.status
    db.add(test)
    await db.commit()
    await db.refresh(test)
    return TestOut.from_model(await _load_test(db, test.id))


@router.post("/import", response_model=TestsImportOut, status_code=status.HTTP_201_CREATED)
async def import_tests(
    file: UploadFile, db: DbSession, discipline: Discipline | None = None
) -> TestsImportOut:
    """Добавить тесты из JSON-файла: все или ни одного. Другие данные сервера не меняются.

    `discipline` достаётся тестам, у которых в файле дисциплина не указана.
    """
    raw = await file.read(MAX_IMPORT_SIZE + 1)
    if len(raw) > MAX_IMPORT_SIZE:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Файл больше 5 МБ")
    try:
        bodies = parse_tests_file(raw, discipline)
    except ImportDataError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    except ImportFileError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error

    tests = [_build_test(body) for body in bodies]
    db.add_all(tests)
    try:
        await db.flush()
        imported = [TestImportedItem(id=test.id, title=test.title) for test in tests]
        await db.commit()
    except DBAPIError as error:
        # Схема такое пропускает, а PostgreSQL нет: например, символ \u0000 в тексте.
        await db.rollback()
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "База данных отклонила содержимое файла (возможно, в тексте есть недопустимые "
            "символы или слишком большие числа). Ни один тест не добавлен",
        ) from error
    return TestsImportOut(created=len(imported), tests=imported)


@router.post("/bulk-delete", status_code=status.HTTP_204_NO_CONTENT)
async def bulk_delete_tests(body: TestsBulkDelete, db: DbSession) -> None:
    """Удалить несколько тестов: все или ни одного. Как и при обычном удалении, оценки остаются."""
    ids = set(body.ids)
    found = set(await db.scalars(select(Test.id).where(Test.id.in_(ids)).with_for_update()))
    if missing := sorted(ids - found):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"Тесты не найдены: {', '.join(map(str, missing))}. Ни один тест не удалён",
        )
    # Вопросы, запуски и попытки удаляет каскад внешних ключей в базе.
    await db.execute(delete(Test).where(Test.id.in_(ids)))
    await db.commit()


@router.get("/{test_id}", response_model=TestOut)
async def get_test(test_id: int, db: DbSession) -> TestOut:
    return TestOut.from_model(await _load_test(db, test_id))


@router.put("/{test_id}", response_model=TestOut)
async def update_test(test_id: int, body: TestUpdate, db: DbSession) -> TestOut:
    test = await _load_test(db, test_id)
    test.title = body.title
    if body.discipline is not None:
        test.discipline = body.discipline
    # Старый редактор поле не присылает — тогда допуск не меняется.
    if "lab_key" in body.model_fields_set:
        test.lab_key = body.lab_key
    test.description = body.description
    test.time_limit_sec = body.time_limit_sec
    test.shuffle_questions = body.shuffle_questions
    test.shuffle_options = body.shuffle_options
    test.questions_per_attempt = body.questions_per_attempt
    test.show_result_to_student = body.show_result_to_student
    test.pass_thresholds = body.thresholds.to_db()
    if body.status is not None:
        test.status = body.status
    # Вопросы перезаписываем целиком: редактор присылает полный актуальный список.
    test.questions = _build_questions(body.questions)
    await db.commit()
    return TestOut.from_model(await _load_test(db, test_id))


@router.delete("/{test_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_test(test_id: int, db: DbSession) -> None:
    test = await get_or_404(db, Test, test_id, TEST_NOT_FOUND)
    await db.delete(test)
    await db.commit()


# --- Запуск теста для группы ---


def _session_out(session: TestSession) -> TestSessionOut:
    return TestSessionOut(
        id=session.id,
        test_id=session.test_id,
        test_title=session.test.title,
        discipline=session.test.discipline,  # type: ignore[arg-type]
        group_id=session.group_id,
        group_name=session.group.name,
        status=session.status,  # type: ignore[arg-type]
        starts_at=session.starts_at,
        ends_at=session.ends_at,
        created_at=session.created_at,
        student_ids=session.student_ids,
        lesson_id=session.lesson_id,
    )


async def _load_session(db: DbSession, session_id: int) -> TestSession:
    session = await db.scalar(
        select(TestSession)
        .options(selectinload(TestSession.test), selectinload(TestSession.group))
        .where(TestSession.id == session_id)
    )
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, SESSION_NOT_FOUND)
    return session


@router.get("/sessions/list", response_model=list[TestSessionOut])
async def list_sessions(
    db: DbSession, discipline: Discipline | None = None
) -> list[TestSessionOut]:
    query = (
        select(TestSession)
        .options(selectinload(TestSession.test), selectinload(TestSession.group))
        .order_by(TestSession.created_at.desc(), TestSession.id.desc())
    )
    if discipline is not None:
        query = query.join(Test, Test.id == TestSession.test_id).where(
            Test.discipline == discipline
        )
    sessions = await db.scalars(query)
    return [_session_out(s) for s in sessions]


@router.post("/sessions", response_model=TestSessionOut, status_code=status.HTTP_201_CREATED)
async def launch_session(body: TestSessionCreate, db: DbSession) -> TestSessionOut:
    test = await get_or_404(db, Test, body.test_id, TEST_NOT_FOUND)
    if test.status != "published":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Сначала опубликуйте тест, чтобы запустить его для группы"
        )
    await get_or_404(db, Group, body.group_id, "Группа не найдена")
    if not await db.scalar(select(func.count()).where(Question.test_id == test.id)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "В тесте нет вопросов")
    session = TestSession(
        test_id=body.test_id,
        group_id=body.group_id,
        status="open",
        starts_at=datetime.now(UTC),
    )
    db.add(session)
    await db.commit()
    return _session_out(await _load_session(db, session.id))


@router.get("/sessions/{session_id}", response_model=TestSessionMonitor)
async def session_monitor(session_id: int, db: DbSession) -> TestSessionMonitor:
    session = await _load_session(db, session_id)
    attempts = await db.scalars(
        select(Attempt)
        .options(
            selectinload(Attempt.student),
            selectinload(Attempt.answers),
            selectinload(Attempt.events),
        )
        .where(Attempt.session_id == session_id)
        .order_by(Attempt.id)
    )
    student_total = (
        len(session.student_ids)
        if session.student_ids is not None
        else await db.scalar(select(func.count()).where(Student.group_id == session.group_id))
    )
    briefs = [
        AttemptBrief(
            id=a.id,
            student_id=a.student_id,
            student_name=a.student.short_name,
            status=a.status,  # type: ignore[arg-type]
            score=a.score,
            max_score=a.max_score,
            grade=a.grade,
            answered=len(a.answers),
            question_count=len(a.question_order),
            deadline_at=a.deadline_at,
            finished_at=a.finished_at,
            last_event=a.events[-1].type if a.events else None,
            violations=len(a.events),
            first_violation_at=a.events[0].created_at if a.events else None,
        )
        for a in attempts
    ]
    monitor = _session_out(session)
    return TestSessionMonitor(
        **monitor.model_dump(), student_total=student_total or 0, attempts=briefs
    )


@router.post("/sessions/{session_id}/close", response_model=TestSessionOut)
async def close_session(session_id: int, db: DbSession) -> TestSessionOut:
    """Завершает запуск: незаконченные попытки сдаются принудительно и получают оценку."""
    session = await _load_session(db, session_id)
    await close_test_session(db, session, session.test)
    await db.commit()
    return _session_out(await _load_session(db, session_id))


# --- Управление попыткой с монитора ---


async def _load_attempt(db: DbSession, attempt_id: int) -> Attempt:
    attempt = await db.scalar(
        select(Attempt)
        .options(selectinload(Attempt.answers), selectinload(Attempt.session))
        .where(Attempt.id == attempt_id)
    )
    if attempt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Попытка не найдена")
    return attempt


@router.post("/attempts/{attempt_id}/continue", status_code=status.HTTP_204_NO_CONTENT)
async def continue_attempt(attempt_id: int, db: DbSession) -> None:
    """После разбора нарушения: разблокировать попытку (таймер не останавливался)."""
    attempt = await _load_attempt(db, attempt_id)
    if attempt.status != "locked":
        raise HTTPException(status.HTTP_409_CONFLICT, "Попытку уже нельзя продолжить")
    if is_expired(attempt):
        # Время вышло, пока решали: попытка сдаётся с тем, что успели, и получает оценку.
        test = await get_or_404(db, Test, attempt.session.test_id, TEST_NOT_FOUND)
        await finalize_attempt(db, attempt, test, status="timed_out")
    else:
        attempt.status = "in_progress"
    await db.commit()


@router.post("/attempts/{attempt_id}/finish", status_code=status.HTTP_204_NO_CONTENT)
async def finish_attempt(attempt_id: int, db: DbSession) -> None:
    """Аннулировать попытку (оценка 2): поймали на списывании и преподаватель завершил."""
    attempt = await _load_attempt(db, attempt_id)
    if attempt.status in ("submitted", "timed_out", "annulled"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Попытка уже завершена")
    test = await get_or_404(db, Test, attempt.session.test_id, TEST_NOT_FOUND)
    await finalize_attempt(
        db, attempt, test, status="annulled", annul_reason="Аннулировано: нарушение на тесте"
    )
    await db.commit()


@router.post("/attempts/{attempt_id}/add-time", status_code=status.HTTP_204_NO_CONTENT)
async def add_time(attempt_id: int, body: AddTime, db: DbSession) -> None:
    attempt = await _load_attempt(db, attempt_id)
    if attempt.status not in ("in_progress", "locked"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Попытка уже завершена")
    attempt.deadline_at = attempt.deadline_at.replace(tzinfo=UTC) + timedelta(seconds=body.seconds)
    await db.commit()
