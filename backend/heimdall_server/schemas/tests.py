from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from heimdall_server.disciplines import Discipline
from heimdall_server.schemas.labs import LabKey

QuestionType = Literal["single", "multiple", "text", "number"]
ToleranceMode = Literal["abs", "percent"]
TestStatus = Literal["draft", "published", "archived"]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]
OptionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


# --- Пороги оценок ---


class Thresholds(BaseModel):
    """Минимальный процент правильных для каждой оценки. Должно быть 5 > 4 > 3."""

    five: Annotated[int, Field(ge=1, le=100)] = 90
    four: Annotated[int, Field(ge=1, le=100)] = 75
    three: Annotated[int, Field(ge=1, le=100)] = 60

    @model_validator(mode="after")
    def _ordered(self) -> "Thresholds":
        if not (self.five > self.four > self.three):
            raise ValueError("Пороги должны убывать: 5 > 4 > 3")
        return self

    def to_db(self) -> dict[str, int]:
        return {"5": self.five, "4": self.four, "3": self.three}

    @classmethod
    def from_db(cls, data: dict[str, int]) -> "Thresholds":
        return cls(five=data.get("5", 90), four=data.get("4", 75), three=data.get("3", 60))


# --- Варианты и вопросы (сторона преподавателя) ---


class OptionIn(BaseModel):
    text: OptionText
    is_correct: bool = False


class QuestionIn(BaseModel):
    type: QuestionType
    text: QuestionText
    points: Annotated[int, Field(ge=1, le=100)] = 1
    options: list[OptionIn] = Field(default_factory=list, max_length=12)
    accepted_answers: list[Annotated[str, StringConstraints(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=20
    )
    number_value: float | None = None
    tolerance: Annotated[float, Field(ge=0)] | None = None
    tolerance_mode: ToleranceMode = "abs"

    @model_validator(mode="after")
    def _consistent(self) -> "QuestionIn":
        if self.type in ("single", "multiple"):
            if len(self.options) < 2:
                raise ValueError("Нужно минимум два варианта ответа")
            correct = sum(1 for o in self.options if o.is_correct)
            if correct == 0:
                raise ValueError("Отметьте хотя бы один правильный вариант")
            if self.type == "single" and correct != 1:
                raise ValueError("Для одиночного выбора правильный вариант должен быть один")
        elif self.type == "text":
            if not self.accepted_answers:
                raise ValueError("Укажите хотя бы один принимаемый ответ")
        elif self.type == "number":
            if self.number_value is None:
                raise ValueError("Укажите эталонное значение")
        return self


class OptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    is_correct: bool


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    type: QuestionType
    text: str
    points: int
    options: list[OptionOut]
    accepted_answers: list[str] | None
    number_value: float | None
    tolerance: float | None
    tolerance_mode: ToleranceMode


# --- Тесты ---


class TestBase(BaseModel):
    title: Title
    # Старые клиенты не присылают дисциплину: тест тогда относится к СКРС.
    discipline: Discipline = "skrs"
    description: Annotated[str, StringConstraints(max_length=5000)] | None = None
    time_limit_sec: Annotated[int, Field(ge=10, le=86400)] = 1800
    shuffle_questions: bool = True
    shuffle_options: bool = True
    questions_per_attempt: Annotated[int, Field(ge=1)] | None = None
    show_result_to_student: bool = True
    thresholds: Thresholds = Field(default_factory=Thresholds)
    # Тест-допуск к практическому занятию; None — обычный тест.
    lab_key: LabKey | None = None


class TestCreate(TestBase):
    questions: list[QuestionIn] = Field(default_factory=list, max_length=200)


class TestCreateIn(TestCreate):
    """Создание теста из редактора. У загрузки из файла статуса нет: там всегда черновик."""

    status: Literal["draft", "published"] = "draft"


class TestUpdate(TestCreate):
    status: TestStatus | None = None
    # None — дисциплина не меняется (иначе старый редактор сбросил бы её при сохранении).
    discipline: Discipline | None = None


class TestListItem(BaseModel):
    id: int
    title: str
    status: TestStatus
    discipline: Discipline
    lab_key: LabKey | None
    question_count: int
    time_limit_sec: int
    created_at: datetime


class TestOut(TestBase):
    id: int
    status: TestStatus
    created_at: datetime
    questions: list[QuestionOut]

    @classmethod
    def from_model(cls, test: object) -> "TestOut":
        from heimdall_server.models import Test

        assert isinstance(test, Test)
        return cls(
            id=test.id,
            title=test.title,
            description=test.description,
            time_limit_sec=test.time_limit_sec,
            shuffle_questions=test.shuffle_questions,
            shuffle_options=test.shuffle_options,
            questions_per_attempt=test.questions_per_attempt,
            show_result_to_student=test.show_result_to_student,
            thresholds=Thresholds.from_db(test.pass_thresholds),
            status=test.status,  # type: ignore[arg-type]
            discipline=test.discipline,  # type: ignore[arg-type]
            lab_key=test.lab_key,  # type: ignore[arg-type]
            created_at=test.created_at,
            questions=[QuestionOut.model_validate(q) for q in test.questions],
        )


# --- Загрузка тестов из файла и массовое удаление ---


class TestImportedItem(BaseModel):
    id: int
    title: str


class TestsImportOut(BaseModel):
    created: int
    tests: list[TestImportedItem]


class TestsBulkDelete(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=1000)


# --- Запуск теста для группы и монитор ---


class TestSessionCreate(BaseModel):
    test_id: int
    group_id: int


class AttemptBrief(BaseModel):
    id: int
    student_id: int
    student_name: str
    status: Literal["in_progress", "locked", "submitted", "timed_out", "annulled"]
    score: float | None
    max_score: float | None
    grade: int | None
    answered: int
    # Сколько вопросов досталось студенту в этой попытке (выборка из банка).
    question_count: int
    deadline_at: datetime
    finished_at: datetime | None
    last_event: str | None
    # Нарушения считаются за всю попытку: «Продолжить» снимает блокировку, но не историю.
    violations: int
    first_violation_at: datetime | None


class TestSessionOut(BaseModel):
    id: int
    test_id: int
    test_title: str
    discipline: Discipline
    group_id: int
    group_name: str
    status: Literal["open", "closed"]
    starts_at: datetime
    ends_at: datetime | None
    created_at: datetime
    # Кому доступен тест; None — всей группе. Тесты ПРЗ — только обучающимся своего РМ.
    student_ids: list[int] | None = None
    lesson_id: int | None = None


class TestSessionMonitor(TestSessionOut):
    student_total: int
    attempts: list[AttemptBrief]


class AddTime(BaseModel):
    seconds: Annotated[int, Field(ge=10, le=7200)]
