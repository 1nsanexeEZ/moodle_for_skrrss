from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, func, select

from heimdall_server.models import Grade, Student
from heimdall_server.schemas.students import StudentListItem, StudentOut


def students_with_stats() -> Select[tuple[Student, int, Any]]:
    """Студенты вместе с количеством оценок и средним баллом."""
    stats = (
        select(
            Grade.student_id,
            func.count(Grade.id).label("grades_count"),
            func.avg(Grade.value).label("average_grade"),
        )
        .group_by(Grade.student_id)
        .subquery()
    )
    return (
        select(Student, func.coalesce(stats.c.grades_count, 0), stats.c.average_grade)
        .outerjoin(stats, stats.c.student_id == Student.id)
        .order_by(Student.last_name, Student.first_name, Student.middle_name)
    )


def to_list_items[T: StudentListItem](
    rows: Sequence[tuple[Student, int, Any]], model: type[T] = StudentListItem
) -> list[T]:
    items = []
    for student, grades_count, average in rows:
        data = StudentOut.model_validate(student).model_dump()
        if model is not StudentListItem:
            data["group"] = student.group
        items.append(
            model(
                **data,
                grades_count=grades_count,
                average_grade=round(float(average), 2) if average is not None else None,
            )
        )
    return items


def name_key(last_name: str, first_name: str, middle_name: str | None) -> tuple[str, str, str]:
    return (last_name.lower(), first_name.lower(), (middle_name or "").lower())
