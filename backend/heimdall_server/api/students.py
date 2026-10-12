from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from heimdall_server.api.common import escape_like, get_or_404, teacher_required
from heimdall_server.api.deps import DbSession
from heimdall_server.models import Grade, Group, Student
from heimdall_server.schemas.students import (
    GradeCreate,
    GradeOut,
    GradeUpdate,
    StudentOut,
    StudentUpdate,
    StudentWithGroup,
)
from heimdall_server.services.codes import generate_unique_codes
from heimdall_server.services.students import students_with_stats, to_list_items

router = APIRouter(tags=["Студенты и оценки"], dependencies=teacher_required)

STUDENT_NOT_FOUND = "Студент не найден"
GRADE_NOT_FOUND = "Оценка не найдена"


async def _student_with_group(db: DbSession, student_id: int) -> StudentWithGroup:
    rows = await db.execute(
        students_with_stats().options(selectinload(Student.group)).where(Student.id == student_id)
    )
    items = to_list_items(rows.all(), StudentWithGroup)
    if not items:
        raise HTTPException(status.HTTP_404_NOT_FOUND, STUDENT_NOT_FOUND)
    return items[0]


@router.get("/students", response_model=list[StudentWithGroup])
async def search_students(
    db: DbSession,
    search: str | None = Query(None, max_length=100),
    group_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
) -> list[StudentWithGroup]:
    query = students_with_stats().options(selectinload(Student.group))
    if search and search.strip():
        full_name = func.concat_ws(" ", Student.last_name, Student.first_name, Student.middle_name)
        query = query.where(full_name.ilike(f"%{escape_like(search.strip())}%", escape="\\"))
    if group_id is not None:
        query = query.where(Student.group_id == group_id)
    rows = await db.execute(query.limit(limit))
    return to_list_items(rows.all(), StudentWithGroup)


@router.get("/students/{student_id}", response_model=StudentWithGroup)
async def get_student(student_id: int, db: DbSession) -> StudentWithGroup:
    return await _student_with_group(db, student_id)


@router.patch("/students/{student_id}", response_model=StudentWithGroup)
async def update_student(student_id: int, body: StudentUpdate, db: DbSession) -> StudentWithGroup:
    student = await get_or_404(db, Student, student_id, STUDENT_NOT_FOUND)
    fields = body.model_fields_set
    if body.group_id is not None:
        await get_or_404(db, Group, body.group_id, "Группа не найдена")
        student.group_id = body.group_id
    if body.last_name is not None:
        student.last_name = body.last_name
    if body.first_name is not None:
        student.first_name = body.first_name
    if "middle_name" in fields:
        student.middle_name = body.middle_name
    await db.commit()
    db.expire_all()
    return await _student_with_group(db, student_id)


@router.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student(student_id: int, db: DbSession) -> None:
    student = await get_or_404(db, Student, student_id, STUDENT_NOT_FOUND)
    await db.delete(student)
    await db.commit()


@router.post("/students/{student_id}/regenerate-code", response_model=StudentOut)
async def regenerate_code(student_id: int, db: DbSession) -> Student:
    student = await get_or_404(db, Student, student_id, STUDENT_NOT_FOUND)
    [student.code] = await generate_unique_codes(db, 1)
    await db.commit()
    return student


# --- Оценки ---


@router.get("/students/{student_id}/grades", response_model=list[GradeOut])
async def list_grades(student_id: int, db: DbSession) -> list[Grade]:
    await get_or_404(db, Student, student_id, STUDENT_NOT_FOUND)
    grades = await db.scalars(
        select(Grade)
        .where(Grade.student_id == student_id)
        .order_by(Grade.created_at.desc(), Grade.id.desc())
    )
    return list(grades)


@router.post(
    "/students/{student_id}/grades", response_model=GradeOut, status_code=status.HTTP_201_CREATED
)
async def add_grade(student_id: int, body: GradeCreate, db: DbSession) -> Grade:
    await get_or_404(db, Student, student_id, STUDENT_NOT_FOUND)
    grade = Grade(student_id=student_id, source_type="manual", **body.model_dump())
    db.add(grade)
    await db.commit()
    await db.refresh(grade)
    return grade


@router.patch("/grades/{grade_id}", response_model=GradeOut)
async def update_grade(grade_id: int, body: GradeUpdate, db: DbSession) -> Grade:
    grade = await get_or_404(db, Grade, grade_id, GRADE_NOT_FOUND)
    if body.value is not None:
        grade.value = body.value
    if body.title is not None:
        grade.title = body.title
    if "comment" in body.model_fields_set:
        grade.comment = body.comment
    await db.commit()
    return grade


@router.delete("/grades/{grade_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_grade(grade_id: int, db: DbSession) -> None:
    grade = await get_or_404(db, Grade, grade_id, GRADE_NOT_FOUND)
    await db.delete(grade)
    await db.commit()
