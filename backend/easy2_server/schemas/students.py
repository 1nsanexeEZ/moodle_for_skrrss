from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints


def _empty_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


NamePart = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
OptionalNamePart = Annotated[NamePart | None, BeforeValidator(_empty_to_none)]
GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


# --- Группы ---


class GroupCreate(BaseModel):
    name: GroupName


class GroupUpdate(BaseModel):
    name: GroupName


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime
    student_count: int = 0


class GroupBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


# --- Студенты ---


class StudentName(BaseModel):
    last_name: NamePart
    first_name: NamePart
    middle_name: OptionalNamePart = None


class StudentCreate(StudentName):
    pass


class StudentUpdate(BaseModel):
    last_name: NamePart | None = None
    first_name: NamePart | None = None
    middle_name: OptionalNamePart = None
    group_id: int | None = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    last_name: str
    first_name: str
    middle_name: str | None
    full_name: str
    short_name: str
    code: str
    created_at: datetime


class StudentListItem(StudentOut):
    grades_count: int = 0
    average_grade: float | None = None


class StudentWithGroup(StudentListItem):
    group: GroupBrief


class BulkCreate(BaseModel):
    students: list[StudentCreate] = Field(min_length=1, max_length=500)


class BulkResult(BaseModel):
    created: list[StudentOut]
    skipped: list[StudentName] = Field(description="Уже есть в группе")


class ParseTextRequest(BaseModel):
    text: str = Field(max_length=100_000)


class ParsedStudents(BaseModel):
    students: list[StudentName]
    skipped_lines: list[str]


# --- Оценки ---

GradeValue = Annotated[int, Field(ge=2, le=5)]
GradeTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
GradeComment = Annotated[str | None, BeforeValidator(_empty_to_none), Field(max_length=1000)]


class GradeCreate(BaseModel):
    value: GradeValue
    title: GradeTitle
    comment: GradeComment = None


class GradeUpdate(BaseModel):
    value: GradeValue | None = None
    title: GradeTitle | None = None
    comment: GradeComment = None


class GradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    value: int
    source_type: Literal["manual", "test", "lab"]
    source_id: int | None
    title: str
    comment: str | None
    created_at: datetime
