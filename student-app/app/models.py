from dataclasses import dataclass


@dataclass
class StudentSession:
    student_id: int
    group_id: int
    full_name: str
    code: str
    group_name: str
