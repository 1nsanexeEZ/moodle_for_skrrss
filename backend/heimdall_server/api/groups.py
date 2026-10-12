from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from heimdall_server.api.common import get_or_404, teacher_required
from heimdall_server.api.deps import DbSession
from heimdall_server.models import Group, Student
from heimdall_server.schemas.students import (
    BulkCreate,
    BulkResult,
    GroupCreate,
    GroupOut,
    GroupUpdate,
    StudentCreate,
    StudentListItem,
    StudentName,
    StudentOut,
)
from heimdall_server.services.codes import generate_unique_codes
from heimdall_server.services.students import name_key, students_with_stats, to_list_items

router = APIRouter(prefix="/groups", tags=["Группы"], dependencies=teacher_required)

GROUP_NOT_FOUND = "Группа не найдена"


def _group_exists() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "Группа с таким названием уже есть")


async def _group_out(db: DbSession, group: Group) -> GroupOut:
    count = await db.scalar(select(func.count()).where(Student.group_id == group.id))
    return GroupOut(id=group.id, name=group.name, created_at=group.created_at, student_count=count)


@router.get("", response_model=list[GroupOut])
async def list_groups(db: DbSession) -> list[GroupOut]:
    counts = (
        select(Student.group_id, func.count(Student.id).label("cnt"))
        .group_by(Student.group_id)
        .subquery()
    )
    rows = await db.execute(
        select(Group, func.coalesce(counts.c.cnt, 0))
        .outerjoin(counts, counts.c.group_id == Group.id)
        .order_by(Group.name)
    )
    return [
        GroupOut(id=g.id, name=g.name, created_at=g.created_at, student_count=cnt)
        for g, cnt in rows.all()
    ]


@router.post("", response_model=GroupOut, status_code=status.HTTP_201_CREATED)
async def create_group(body: GroupCreate, db: DbSession) -> GroupOut:
    group = Group(name=body.name)
    db.add(group)
    try:
        await db.commit()
    except IntegrityError:
        raise _group_exists() from None
    await db.refresh(group)
    return GroupOut(id=group.id, name=group.name, created_at=group.created_at)


@router.get("/{group_id}", response_model=GroupOut)
async def get_group(group_id: int, db: DbSession) -> GroupOut:
    return await _group_out(db, await get_or_404(db, Group, group_id, GROUP_NOT_FOUND))


@router.patch("/{group_id}", response_model=GroupOut)
async def update_group(group_id: int, body: GroupUpdate, db: DbSession) -> GroupOut:
    group = await get_or_404(db, Group, group_id, GROUP_NOT_FOUND)
    group.name = body.name
    try:
        await db.commit()
    except IntegrityError:
        raise _group_exists() from None
    return await _group_out(db, group)


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(group_id: int, db: DbSession) -> None:
    """Удаляет группу вместе со студентами и их оценками."""
    group = await get_or_404(db, Group, group_id, GROUP_NOT_FOUND)
    await db.delete(group)
    await db.commit()


@router.get("/{group_id}/students", response_model=list[StudentListItem])
async def list_group_students(group_id: int, db: DbSession) -> list[StudentListItem]:
    await get_or_404(db, Group, group_id, GROUP_NOT_FOUND)
    rows = await db.execute(students_with_stats().where(Student.group_id == group_id))
    return to_list_items(rows.all())


@router.post("/{group_id}/students", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
async def create_student(group_id: int, body: StudentCreate, db: DbSession) -> Student:
    await get_or_404(db, Group, group_id, GROUP_NOT_FOUND)
    [code] = await generate_unique_codes(db, 1)
    student = Student(group_id=group_id, code=code, **body.model_dump())
    db.add(student)
    await db.commit()
    await db.refresh(student)
    return student


@router.post("/{group_id}/students/bulk", response_model=BulkResult)
async def bulk_create_students(group_id: int, body: BulkCreate, db: DbSession) -> BulkResult:
    """Массовое добавление (после импорта). Студенты, которые уже есть в группе, пропускаются."""
    await get_or_404(db, Group, group_id, GROUP_NOT_FOUND)
    existing = await db.scalars(select(Student).where(Student.group_id == group_id))
    seen = {name_key(s.last_name, s.first_name, s.middle_name) for s in existing}

    to_create: list[StudentCreate] = []
    skipped: list[StudentName] = []
    for item in body.students:
        key = name_key(item.last_name, item.first_name, item.middle_name)
        if key in seen:
            skipped.append(StudentName.model_validate(item.model_dump()))
            continue
        seen.add(key)
        to_create.append(item)

    codes = await generate_unique_codes(db, len(to_create))
    students = [
        Student(group_id=group_id, code=code, **item.model_dump())
        for item, code in zip(to_create, codes, strict=True)
    ]
    db.add_all(students)
    await db.commit()
    for student in students:
        await db.refresh(student)
    return BulkResult(
        created=[StudentOut.model_validate(s) for s in students],
        skipped=skipped,
    )


@router.post("/{group_id}/regenerate-codes", response_model=list[StudentListItem])
async def regenerate_group_codes(group_id: int, db: DbSession) -> list[StudentListItem]:
    """Новые коды всем студентам группы (например, в начале семестра)."""
    await get_or_404(db, Group, group_id, GROUP_NOT_FOUND)
    students = list(await db.scalars(select(Student).where(Student.group_id == group_id)))
    codes = await generate_unique_codes(db, len(students))
    for student, code in zip(students, codes, strict=True):
        student.code = code
    await db.commit()
    rows = await db.execute(students_with_stats().where(Student.group_id == group_id))
    return to_list_items(rows.all())
