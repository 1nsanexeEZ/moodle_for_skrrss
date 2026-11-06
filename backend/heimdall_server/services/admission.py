"""Допуск к практическому занятию: студент сдал тест-допуск этого занятия на 3 и выше.

Тест-допуск — тест с `lab_key` занятия. Если таких тестов нет, допуск не требуется.
"""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.models import Attempt, Test, TestSession

PASSING_GRADE = 3
# Попытка засчитывается, только если она завершена: сдана сама или по истечении времени.
FINISHED_STATUSES = ("submitted", "timed_out")


async def admission_tests(db: AsyncSession, lab_key: str) -> list[Test]:
    return list(await db.scalars(select(Test).where(Test.lab_key == lab_key).order_by(Test.id)))


async def admitted_students(db: AsyncSession, lab_key: str, student_ids: Iterable[int]) -> set[int]:
    """Кто из студентов сдал хотя бы один тест-допуск занятия."""
    ids = set(student_ids)
    if not ids:
        return set()
    return set(
        await db.scalars(
            select(Attempt.student_id)
            .join(TestSession, TestSession.id == Attempt.session_id)
            .join(Test, Test.id == TestSession.test_id)
            .where(
                Test.lab_key == lab_key,
                Attempt.student_id.in_(ids),
                Attempt.status.in_(FINISHED_STATUSES),
                Attempt.grade >= PASSING_GRADE,
            )
            .distinct()
        )
    )
