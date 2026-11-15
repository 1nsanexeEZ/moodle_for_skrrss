"""Тесты, запуски для групп, попытки студентов и события нарушений.

Главный принцип: правильные ответы и подсчёт баллов живут только на сервере. Студенту
уходят вопросы без признака правильности, а оценку 2–5 считает сервер по порогам теста.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from heimdall_server.models.student import Group, Student

# Типы вопросов и статусы попыток хранятся строками, чтобы миграции не зависели от Enum в БД.
QUESTION_TYPES = ("single", "multiple", "text", "number")
TEST_STATUSES = ("draft", "published", "archived")
SESSION_STATUSES = ("open", "closed")
ATTEMPT_STATUSES = ("in_progress", "locked", "submitted", "timed_out", "annulled")

# Пороги оценок в процентах по умолчанию (значение процентов правильных → оценка).
DEFAULT_THRESHOLDS: dict[str, int] = {"5": 90, "4": 75, "3": 60}


class Test(CreatedAtMixin, Base):
    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    time_limit_sec: Mapped[int] = mapped_column(Integer, default=1800)
    shuffle_questions: Mapped[bool] = mapped_column(default=True)
    shuffle_options: Mapped[bool] = mapped_column(default=True)
    # Сколько вопросов показать студенту (выборка из банка). None — все.
    questions_per_attempt: Mapped[int | None]
    show_result_to_student: Mapped[bool] = mapped_column(default=True)
    # {"5": 90, "4": 75, "3": 60} — минимальный процент для каждой оценки.
    pass_thresholds: Mapped[dict[str, int]] = mapped_column(
        JSONB, default=lambda: dict(DEFAULT_THRESHOLDS)
    )
    status: Mapped[str] = mapped_column(String(20), default="draft")
    discipline: Mapped[str] = mapped_column(String(20), default="skrs", server_default="skrs")
    # Тест-допуск к практическому занятию (ключ из services/lab_catalog): без сданного теста
    # студента нельзя назначить на занятие. None — обычный тест.
    lab_key: Mapped[str | None] = mapped_column(String(80), index=True)

    questions: Mapped[list["Question"]] = relationship(
        back_populates="test",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Question.position",
    )
    sessions: Mapped[list["TestSession"]] = relationship(
        back_populates="test", cascade="all, delete-orphan", passive_deletes=True
    )


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (CheckConstraint("points > 0", name="points_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(default=0)
    type: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    points: Mapped[int] = mapped_column(default=1)
    # Для типа text: список принимаемых ответов (без учёта регистра и лишних пробелов).
    accepted_answers: Mapped[list[str] | None] = mapped_column(JSONB)
    # Для типа number: эталон и допуск.
    number_value: Mapped[float | None] = mapped_column(Float)
    tolerance: Mapped[float | None] = mapped_column(Float)
    tolerance_mode: Mapped[str] = mapped_column(String(10), default="abs")

    test: Mapped[Test] = relationship(back_populates="questions")
    options: Mapped[list["QuestionOption"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="QuestionOption.position",
    )


class QuestionOption(Base):
    __tablename__ = "question_options"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(default=0)
    text: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(default=False)

    question: Mapped[Question] = relationship(back_populates="options")


class TestSession(CreatedAtMixin, Base):
    """Запуск теста для группы: «333 пишет этот тест прямо сейчас»."""

    __tablename__ = "test_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime | None]
    # Кому из группы доступен тест; None — всей группе. ПРЗ даёт тест по РМ только тем, кто на нём.
    student_ids: Mapped[list[int] | None] = mapped_column(JSONB)
    # Тестирование в составе ПРЗ и номер смены; None — отдельный запуск.
    lesson_id: Mapped[int | None] = mapped_column(
        ForeignKey("practice_lessons.id", ondelete="SET NULL"), index=True
    )
    lesson_round: Mapped[int | None]

    def allows(self, student_id: int) -> bool:
        return self.student_ids is None or student_id in self.student_ids

    test: Mapped[Test] = relationship(back_populates="sessions")
    group: Mapped["Group"] = relationship()
    attempts: Mapped[list["Attempt"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )


class Attempt(CreatedAtMixin, Base):
    """Попытка одного студента по одному запуску. У студента ровно одна попытка на запуск."""

    __tablename__ = "attempts"
    __table_args__ = (UniqueConstraint("session_id", "student_id", name="one_per_student"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("test_sessions.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="in_progress")
    started_at: Mapped[datetime]
    deadline_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    score: Mapped[float | None] = mapped_column(Float)
    max_score: Mapped[float | None] = mapped_column(Float)
    grade: Mapped[int | None]
    # Порядок вопросов именно для этой попытки (id вопросов в показанном порядке).
    question_order: Mapped[list[int]] = mapped_column(JSONB, default=list)

    session: Mapped[TestSession] = relationship(back_populates="attempts")
    student: Mapped["Student"] = relationship()
    answers: Mapped[list["AttemptAnswer"]] = relationship(
        back_populates="attempt", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list["IntegrityEvent"]] = relationship(
        back_populates="attempt",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="IntegrityEvent.created_at",
    )


class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id", name="one_answer"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("attempts.id", ondelete="CASCADE"), index=True
    )
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    selected_option_ids: Mapped[list[int] | None] = mapped_column(JSONB)
    text_value: Mapped[str | None] = mapped_column(Text)
    is_correct: Mapped[bool | None]
    points: Mapped[float | None] = mapped_column(Float)
    answered_at: Mapped[datetime]

    attempt: Mapped[Attempt] = relationship(back_populates="answers")


class IntegrityEvent(CreatedAtMixin, Base):
    """Зафиксированное нарушение: свернул окно, Alt+Tab, запрещённая программа и т.п."""

    __tablename__ = "integrity_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("attempts.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(50))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    attempt: Mapped[Attempt] = relationship(back_populates="events")
