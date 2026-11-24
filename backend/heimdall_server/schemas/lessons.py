from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from heimdall_server.schemas.labs import HintMode, LabKey
from heimdall_server.schemas.students import GradeValue

LessonStatus = Literal["active", "completed"]
Seating = dict[LabKey, Annotated[list[int], Field(max_length=50)]]


class LessonCreate(BaseModel):
    """План ПРЗ: группа, РМ по порядку ротации, тест по каждому РМ и рассадка первой смены."""

    group_id: int
    hint_mode: HintMode = "training"
    lab_keys: Annotated[list[LabKey], Field(min_length=2, max_length=8)]
    # Тест по РМ: {lab_key: test_id}. None — тест-допуск каждого РМ (перед РМ обучающийся пишет его
    # допуск); РМ без теста — тестирования по нему нет.
    test_ids: dict[LabKey, int] | None = None
    seating: Seating

    @model_validator(mode="after")
    def _unique_rms(self) -> "LessonCreate":
        if len(self.lab_keys) != len(set(self.lab_keys)):
            raise ValueError("Каждое РМ в практическом занятии — один раз")
        return self


class LessonUpdate(BaseModel):
    """Правка идущего ПРЗ. Рассадка меняется только у текущей смены и только до её запусков."""

    hint_mode: HintMode | None = None
    test_ids: dict[LabKey, int] | None = None
    seating: Seating | None = None


class LessonTestsIn(BaseModel):
    """Какие РМ тестировать; пусто — все РМ текущей смены, где теста ещё не было."""

    lab_keys: list[LabKey] = []


class LessonRmOut(BaseModel):
    lab_key: LabKey
    title: str
    short_title: str
    test_id: int | None
    test_title: str | None


class LessonTestSessionOut(BaseModel):
    id: int
    status: Literal["open", "closed"]
    finished: int  # сколько обучающихся РМ сдали тест
    total: int


class LessonLaunchOut(BaseModel):
    id: int
    status: Literal["active", "completed", "cancelled"]
    hint_mode: HintMode


class LessonSeatOut(BaseModel):
    """Обучающийся на РМ в смене и его оценки за неё."""

    student_id: int
    full_name: str
    # Тест-допуск по РМ: оценка завершённой попытки и её статус (None — не начинал).
    test_grade: GradeValue | None = None
    test_status: str | None = None
    # Допущен к РМ: тест этой смены сдан на 3 и выше. None — тест ещё не сдан.
    admitted: bool | None = None
    # Оценка за работу на РМ в журнале и подсказка по проценту выполнения.
    lab_grade: GradeValue | None = None
    suggested_grade: GradeValue | None = None
    best_percent: int | None = None


class LessonRoundRmOut(BaseModel):
    lab_key: LabKey
    students: list[LessonSeatOut]
    test_session: LessonTestSessionOut | None
    launch: LessonLaunchOut | None


class LessonRoundOut(BaseModel):
    number: int
    rms: list[LessonRoundRmOut]


class LessonStudentOut(BaseModel):
    id: int
    full_name: str


class LessonOut(BaseModel):
    id: int
    group_id: int
    group_name: str
    status: LessonStatus
    hint_mode: HintMode
    started_at: datetime
    ended_at: datetime | None
    current_round: int
    rms: list[LessonRmOut]
    rounds: list[LessonRoundOut]
    # Вся группа: для правки рассадки (обучающийся мог прийти позже).
    group_students: list[LessonStudentOut]


class LessonBrief(BaseModel):
    id: int
    group_id: int
    group_name: str
    status: LessonStatus
    hint_mode: HintMode
    started_at: datetime
    ended_at: datetime | None
    current_round: int
    rm_titles: list[str]
    student_count: int
