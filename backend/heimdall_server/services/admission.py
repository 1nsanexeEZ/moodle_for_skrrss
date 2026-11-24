"""Допуск к практическому занятию: студент сдал тест-допуск этого занятия на 3 и выше.

Тест-допуск — тест с `lab_key` занятия. Если таких тестов нет, допуск не требуется. На практическом
занятии допуском считается и тест, который это занятие запускало по этому РМ: его могли выбрать до
того, как допуском РМ стал другой тест.
"""

from collections.abc import Iterable

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.models import Attempt, PracticeLesson, Test, TestSession

PASSING_GRADE = 3
# Попытка засчитывается, только если она завершена: сдана сама или по истечении времени.
FINISHED_STATUSES = ("submitted", "timed_out")


async def admission_tests(db: AsyncSession, lab_key: str) -> list[Test]:
    return list(await db.scalars(select(Test).where(Test.lab_key == lab_key).order_by(Test.id)))


async def admitted_students(
    db: AsyncSession,
    lab_key: str,
    student_ids: Iterable[int],
    lesson: PracticeLesson | None = None,
) -> set[int]:
    """Кто из студентов сдал хотя бы один тест-допуск занятия (или тест РМ на этом занятии)."""
    ids = set(student_ids)
    if not ids:
        return set()
    admission = Test.lab_key == lab_key
    lesson_test = lesson.test_ids.get(lab_key) if lesson is not None else None
    if lesson is not None and lesson_test is not None:
        admission = or_(admission, and_(TestSession.lesson_id == lesson.id, Test.id == lesson_test))
    return set(
        await db.scalars(
            select(Attempt.student_id)
            .join(TestSession, TestSession.id == Attempt.session_id)
            .join(Test, Test.id == TestSession.test_id)
            .where(
                admission,
                Attempt.student_id.in_(ids),
                Attempt.status.in_(FINISHED_STATUSES),
                Attempt.grade >= PASSING_GRADE,
            )
            .distinct()
        )
    )
