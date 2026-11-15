"""Прохождение теста приложением студента.

Поведение по безопасности:
- варианты отдаются без признака правильности;
- оценку и баллы считает только сервер (см. services/attempts.py);
- каждый ответ сразу сохраняется — после перезапуска студент продолжает с того же места;
- при нарушении попытка переходит в `locked`, решение принимает преподаватель.
"""

import random
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from heimdall_server.api.deps import DbSession
from heimdall_server.api.student_app import CurrentStudentSession
from heimdall_server.disciplines import Discipline
from heimdall_server.models import (
    Attempt,
    AttemptAnswer,
    IntegrityEvent,
    Question,
    Test,
    TestSession,
)
from heimdall_server.schemas.student_tests import (
    AnswerIn,
    AttemptState,
    AvailableTest,
    EventIn,
    StudentOption,
    StudentQuestion,
)
from heimdall_server.services.attempts import create_attempt, finalize_attempt, is_expired

router = APIRouter(prefix="/student", tags=["Приложение студента: тесты"])

ATTEMPT_NOT_FOUND = "Попытка не найдена"


async def _owned_attempt(db: DbSession, attempt_id: int, student_id: int) -> Attempt:
    attempt = await db.scalar(
        select(Attempt)
        .options(selectinload(Attempt.answers), selectinload(Attempt.session))
        .where(Attempt.id == attempt_id, Attempt.student_id == student_id)
    )
    if attempt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, ATTEMPT_NOT_FOUND)
    return attempt


async def _state(db: DbSession, attempt: Attempt, test: Test) -> AttemptState:
    questions = {
        q.id: q
        for q in await db.scalars(
            select(Question)
            .options(selectinload(Question.options))
            .where(Question.id.in_(attempt.question_order or [0]))
        )
    }
    answers = {a.question_id: a for a in attempt.answers}
    rng = random.Random(attempt.id)
    out_questions: list[StudentQuestion] = []
    for qid in attempt.question_order:
        question = questions.get(qid)
        if question is None:
            continue
        options = list(question.options)
        if test.shuffle_options and question.type in ("single", "multiple"):
            rng.shuffle(options)
        answer = answers.get(qid)
        out_questions.append(
            StudentQuestion(
                id=question.id,
                type=question.type,  # type: ignore[arg-type]
                text=question.text,
                points=question.points,
                options=[StudentOption(id=o.id, text=o.text) for o in options],
                selected_option_ids=answer.selected_option_ids if answer else None,
                text_value=answer.text_value if answer else None,
            )
        )

    reveal = test.show_result_to_student and attempt.status in (
        "submitted",
        "timed_out",
        "annulled",
    )
    return AttemptState(
        attempt_id=attempt.id,
        status=attempt.status,  # type: ignore[arg-type]
        deadline_at=attempt.deadline_at,
        server_time=datetime.now(UTC),
        test_title=test.title,
        time_limit_sec=test.time_limit_sec,
        show_result_to_student=test.show_result_to_student,
        questions=out_questions,
        grade=attempt.grade if reveal else None,
        score=attempt.score if reveal else None,
        max_score=attempt.max_score if reveal else None,
    )


async def _auto_timeout(db: DbSession, attempt: Attempt, test: Test) -> None:
    """Если время вышло, пока попытка шла, — завершаем по таймеру при ближайшем запросе."""
    if attempt.status == "in_progress" and is_expired(attempt):
        await finalize_attempt(db, attempt, test, status="timed_out")
        await db.commit()
        await db.refresh(attempt)


@router.get("/available", response_model=list[AvailableTest])
async def available_tests(
    session: CurrentStudentSession, db: DbSession, discipline: Discipline | None = None
) -> list[AvailableTest]:
    group_id = session.student.group_id
    query = (
        select(TestSession, Test, func.count(Question.id))
        .join(Test, Test.id == TestSession.test_id)
        .outerjoin(Question, Question.test_id == Test.id)
        .where(TestSession.group_id == group_id, TestSession.status == "open")
        .group_by(TestSession.id, Test.id)
        .order_by(TestSession.created_at.desc())
    )
    if discipline is not None:
        query = query.where(Test.discipline == discipline)
    rows = await db.execute(query)
    result: list[AvailableTest] = []
    for test_session, test, question_count in rows.all():
        if not test_session.allows(session.student_id):
            continue
        attempt = await db.scalar(
            select(Attempt).where(
                Attempt.session_id == test_session.id,
                Attempt.student_id == session.student_id,
            )
        )
        result.append(
            AvailableTest(
                session_id=test_session.id,
                test_title=test.title,
                description=test.description,
                question_count=question_count,
                time_limit_sec=test.time_limit_sec,
                attempt_id=attempt.id if attempt else None,
                attempt_status=attempt.status if attempt else None,  # type: ignore[arg-type]
            )
        )
    return result


@router.post("/sessions/{session_id}/attempt", response_model=AttemptState)
async def start_or_resume(
    session_id: int, session: CurrentStudentSession, db: DbSession
) -> AttemptState:
    test_session = await db.scalar(select(TestSession).where(TestSession.id == session_id))
    if (
        test_session is None
        or test_session.group_id != session.student.group_id
        or not test_session.allows(session.student_id)
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Тест для вашей группы не найден")
    test = await db.get(Test, test_session.test_id)
    assert test is not None

    attempt = await db.scalar(
        select(Attempt)
        .options(selectinload(Attempt.answers))
        .where(Attempt.session_id == session_id, Attempt.student_id == session.student_id)
    )
    if attempt is None:
        if test_session.status != "open":
            raise HTTPException(status.HTTP_409_CONFLICT, "Запуск теста уже завершён")
        attempt = await create_attempt(db, test_session, test, session.student)
        await db.commit()
        attempt = await _owned_attempt(db, attempt.id, session.student_id)
    else:
        await _auto_timeout(db, attempt, test)
    return await _state(db, attempt, test)


@router.get("/attempts/{attempt_id}", response_model=AttemptState)
async def attempt_state(
    attempt_id: int, session: CurrentStudentSession, db: DbSession
) -> AttemptState:
    attempt = await _owned_attempt(db, attempt_id, session.student_id)
    test = await db.get(Test, attempt.session.test_id)
    assert test is not None
    await _auto_timeout(db, attempt, test)
    return await _state(db, attempt, test)


@router.put("/attempts/{attempt_id}/answers/{question_id}", response_model=AttemptState)
async def save_answer(
    attempt_id: int,
    question_id: int,
    body: AnswerIn,
    session: CurrentStudentSession,
    db: DbSession,
) -> AttemptState:
    attempt = await _owned_attempt(db, attempt_id, session.student_id)
    test = await db.get(Test, attempt.session.test_id)
    assert test is not None
    if attempt.status != "in_progress":
        raise HTTPException(status.HTTP_409_CONFLICT, "Сейчас отвечать нельзя")
    if is_expired(attempt):
        await finalize_attempt(db, attempt, test, status="timed_out")
        await db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Время вышло")
    if question_id not in (attempt.question_order or []):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Вопрос не входит в эту попытку")

    answer = next((a for a in attempt.answers if a.question_id == question_id), None)
    if answer is None:
        answer = AttemptAnswer(
            attempt_id=attempt.id, question_id=question_id, answered_at=datetime.now(UTC)
        )
        db.add(answer)
    answer.selected_option_ids = body.selected_option_ids
    answer.text_value = body.text_value
    answer.answered_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(attempt)
    return await _state(db, attempt, test)


@router.post("/attempts/{attempt_id}/submit", response_model=AttemptState)
async def submit_attempt(
    attempt_id: int, session: CurrentStudentSession, db: DbSession
) -> AttemptState:
    attempt = await _owned_attempt(db, attempt_id, session.student_id)
    test = await db.get(Test, attempt.session.test_id)
    assert test is not None
    if attempt.status in ("submitted", "timed_out", "annulled"):
        return await _state(db, attempt, test)
    if attempt.status == "locked":
        raise HTTPException(status.HTTP_409_CONFLICT, "Попытка заблокирована преподавателем")
    final_status = "timed_out" if is_expired(attempt) else "submitted"
    await finalize_attempt(db, attempt, test, status=final_status)
    await db.commit()
    await db.refresh(attempt)
    return await _state(db, attempt, test)


@router.post("/attempts/{attempt_id}/events", response_model=AttemptState)
async def report_event(
    attempt_id: int,
    body: EventIn,
    session: CurrentStudentSession,
    db: DbSession,
) -> AttemptState:
    """Приложение сообщает о нарушении. Попытка блокируется — решает преподаватель."""
    attempt = await _owned_attempt(db, attempt_id, session.student_id)
    test = await db.get(Test, attempt.session.test_id)
    assert test is not None
    db.add(IntegrityEvent(attempt_id=attempt.id, type=body.type, details=body.details))
    if attempt.status == "in_progress":
        attempt.status = "locked"
    await db.commit()
    await db.refresh(attempt)
    return await _state(db, attempt, test)
