"""Создание попытки, выбор и перемешивание вопросов, финализация с оценкой."""

import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from heimdall_server.models import (
    Attempt,
    Grade,
    Question,
    Student,
    Test,
    TestSession,
)
from heimdall_server.services.grading import grade_answer, grade_to_value


async def load_test_questions(db: AsyncSession, test_id: int) -> list[Question]:
    return list(
        await db.scalars(
            select(Question)
            .options(selectinload(Question.options))
            .where(Question.test_id == test_id)
            .order_by(Question.position, Question.id)
        )
    )


def pick_question_order(test: Test, questions: list[Question]) -> list[int]:
    """Порядок (и выборка) вопросов для конкретной попытки по настройкам теста."""
    ids = [q.id for q in questions]
    if test.shuffle_questions:
        random.shuffle(ids)
    if test.questions_per_attempt is not None:
        ids = ids[: test.questions_per_attempt]
    return ids


async def create_attempt(
    db: AsyncSession, session: TestSession, test: Test, student: Student
) -> Attempt:
    questions = await load_test_questions(db, test.id)
    now = datetime.now(UTC)
    deadline = now + timedelta(seconds=test.time_limit_sec)
    if session.ends_at is not None and session.ends_at < deadline:
        deadline = session.ends_at
    attempt = Attempt(
        session_id=session.id,
        student_id=student.id,
        status="in_progress",
        started_at=now,
        deadline_at=deadline,
        question_order=pick_question_order(test, questions),
    )
    db.add(attempt)
    await db.flush()
    return attempt


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def is_expired(attempt: Attempt, now: datetime | None = None) -> bool:
    return (now or datetime.now(UTC)) >= _aware(attempt.deadline_at)


async def finalize_attempt(
    db: AsyncSession,
    attempt: Attempt,
    test: Test,
    *,
    status: str,
    annul_reason: str | None = None,
) -> None:
    """Проверяет ответы, ставит оценку 2–5 и создаёт запись в журнале.

    `status` — итоговый статус попытки: submitted, timed_out или annulled. При аннулировании
    (поймали на списывании и преподаватель нажал «Завершить») оценка всегда 2.
    """
    questions = {q.id: q for q in await load_test_questions(db, test.id)}
    answers = {a.question_id: a for a in attempt.answers}

    score = 0.0
    max_score = 0.0
    for qid in attempt.question_order:
        question = questions.get(qid)
        if question is None:
            continue
        max_score += float(question.points)
        answer = answers.get(qid)
        if answer is None:
            continue
        correct, points = grade_answer(question, answer.selected_option_ids, answer.text_value)
        answer.is_correct = correct
        answer.points = points
        score += points

    attempt.status = status
    attempt.finished_at = datetime.now(UTC)
    attempt.score = score
    attempt.max_score = max_score
    if status == "annulled":
        attempt.grade = 2
    else:
        attempt.grade = grade_to_value(score, max_score, test.pass_thresholds)

    comment = annul_reason or (
        f"{int(score)} из {int(max_score)} баллов"
        if max_score.is_integer() and score.is_integer()
        else f"{score:g} из {max_score:g} баллов"
    )
    db.add(
        Grade(
            student_id=attempt.student_id,
            value=attempt.grade,
            source_type="test",
            source_id=test.id,
            title=test.title,
            comment=comment,
        )
    )


async def close_test_session(db: AsyncSession, session: TestSession, test: Test) -> None:
    """Завершить запуск теста: незаконченные попытки сдаются принудительно и получают оценку."""
    session.status = "closed"
    session.ends_at = datetime.now(UTC)
    attempts = await db.scalars(
        select(Attempt)
        .options(selectinload(Attempt.answers))
        .where(Attempt.session_id == session.id, Attempt.status.in_(("in_progress", "locked")))
    )
    for attempt in attempts:
        await finalize_attempt(db, attempt, test, status="timed_out")
