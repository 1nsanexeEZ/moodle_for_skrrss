from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from heimdall_server.schemas.students import GradeOut

StudentGroupName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)
]
StudentFullName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=302)
]
AccessCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=20)]


class StudentSessionCreate(BaseModel):
    group_name: StudentGroupName
    full_name: StudentFullName
    code: AccessCode


class StudentSessionOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    student_id: int
    group_id: int
    group_name: str
    full_name: str


class StudentProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    full_name: str
    group_name: str


StudentGradesOut = list[GradeOut]
