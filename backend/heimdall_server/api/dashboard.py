from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from heimdall_server.api.common import teacher_required
from heimdall_server.api.deps import DbSession
from heimdall_server.models import Grade, Group, Student

router = APIRouter(prefix="/dashboard", tags=["Главная"], dependencies=teacher_required)


class RecentGrade(BaseModel):
    id: int
    value: int
    title: str
    created_at: datetime
    student_id: int
    student_name: str
    group_name: str


class DashboardSummary(BaseModel):
    groups: int
    students: int
    grades: int
    average_grade: float | None
    recent_grades: list[RecentGrade]


@router.get("/summary", response_model=DashboardSummary)
async def summary(db: DbSession) -> DashboardSummary:
    groups = await db.scalar(select(func.count()).select_from(Group))
    students = await db.scalar(select(func.count()).select_from(Student))
    grades, average = (await db.execute(select(func.count(Grade.id), func.avg(Grade.value)))).one()
    recent = await db.scalars(
        select(Grade)
        .options(selectinload(Grade.student).selectinload(Student.group))
        .order_by(Grade.created_at.desc(), Grade.id.desc())
        .limit(6)
    )
    return DashboardSummary(
        groups=groups or 0,
        students=students or 0,
        grades=grades,
        average_grade=round(float(average), 2) if average is not None else None,
        recent_grades=[
            RecentGrade(
                id=g.id,
                value=g.value,
                title=g.title,
                created_at=g.created_at,
                student_id=g.student_id,
                student_name=g.student.short_name,
                group_name=g.student.group.name,
            )
            for g in recent
        ],
    )
