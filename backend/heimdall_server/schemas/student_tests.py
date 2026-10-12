"""Схемы прохождения теста для приложения студента.

Ключевое отличие от схем преподавателя: студенту уходят варианты БЕЗ `is_correct`, а
результат появляется, только если это разрешено в настройках теста.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints


class AvailableTest(BaseModel):
    """Тест, запущенный для группы студента (одна карточка на главном экране)."""

    session_id: int
    test_title: str
    description: str | None
    question_count: int
    time_limit_sec: int
    attempt_id: int | None
    attempt_status: Literal["in_progress", "locked", "submitted", "timed_out", "annulled"] | None


class StudentOption(BaseModel):
    id: int
    text: str


class StudentQuestion(BaseModel):
    id: int
    type: Literal["single", "multiple", "text", "number"]
    text: str
    points: int
    options: list[StudentOption]
    # Текущий сохранённый ответ (чтобы продолжить с того же места после перезапуска).
    selected_option_ids: list[int] | None = None
    text_value: str | None = None


class AttemptState(BaseModel):
    attempt_id: int
    status: Literal["in_progress", "locked", "submitted", "timed_out", "annulled"]
    deadline_at: datetime
    server_time: datetime
    test_title: str
    time_limit_sec: int
    show_result_to_student: bool
    questions: list[StudentQuestion]
    # Заполняется после завершения, если показывать результат студенту разрешено.
    grade: int | None = None
    score: float | None = None
    max_score: float | None = None


class AnswerIn(BaseModel):
    selected_option_ids: list[int] | None = None
    text_value: Annotated[str, StringConstraints(max_length=2000)] | None = None


class EventIn(BaseModel):
    type: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    details: dict | None = Field(default=None)
