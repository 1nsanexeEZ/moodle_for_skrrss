"""Типизированные модели данных приложения студента.

Сервер — единственный источник правды: здесь только то, что он прислал. Правильные ответы
клиенту не приходят, оценку считает сервер.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ServerInfo:
    base_url: str
    name: str = ""
    version: str = ""


@dataclass(frozen=True)
class StudentSession:
    access_token: str
    student_id: int
    group_id: int
    full_name: str
    group_name: str
    expires_at: str


@dataclass(frozen=True)
class AvailableTest:
    session_id: int
    test_title: str
    description: str | None
    question_count: int
    time_limit_sec: int
    attempt_id: int | None
    attempt_status: str | None

    @classmethod
    def from_json(cls, data: dict) -> AvailableTest:
        return cls(
            session_id=int(data["session_id"]),
            test_title=str(data["test_title"]),
            description=data.get("description"),
            question_count=int(data["question_count"]),
            time_limit_sec=int(data["time_limit_sec"]),
            attempt_id=data.get("attempt_id"),
            attempt_status=data.get("attempt_status"),
        )


@dataclass(frozen=True)
class Material:
    id: int
    title: str
    discipline: str
    description: str | None
    filename: str
    size_bytes: int

    @classmethod
    def from_json(cls, data: dict) -> Material:
        return cls(
            id=int(data["id"]),
            title=str(data["title"]),
            discipline=str(data["discipline"]),
            description=data.get("description"),
            filename=str(data["filename"]),
            size_bytes=int(data["size_bytes"]),
        )


@dataclass
class Option:
    id: int
    text: str


@dataclass
class Question:
    id: int
    type: str
    text: str
    points: int
    options: list[Option] = field(default_factory=list)
    selected_option_ids: list[int] = field(default_factory=list)
    text_value: str = ""

    @classmethod
    def from_json(cls, data: dict) -> Question:
        return cls(
            id=int(data["id"]),
            type=str(data["type"]),
            text=str(data["text"]),
            points=int(data["points"]),
            options=[Option(id=int(o["id"]), text=str(o["text"])) for o in data.get("options", [])],
            selected_option_ids=list(data.get("selected_option_ids") or []),
            text_value=str(data.get("text_value") or ""),
        )

    @property
    def answered(self) -> bool:
        if self.type in ("single", "multiple"):
            return bool(self.selected_option_ids)
        return bool(self.text_value.strip())


@dataclass
class AttemptState:
    attempt_id: int
    status: str
    deadline_at: str
    server_time: str
    test_title: str
    time_limit_sec: int
    show_result_to_student: bool
    questions: list[Question]
    grade: int | None
    score: float | None
    max_score: float | None

    @classmethod
    def from_json(cls, data: dict) -> AttemptState:
        return cls(
            attempt_id=int(data["attempt_id"]),
            status=str(data["status"]),
            deadline_at=str(data["deadline_at"]),
            server_time=str(data["server_time"]),
            test_title=str(data["test_title"]),
            time_limit_sec=int(data["time_limit_sec"]),
            show_result_to_student=bool(data["show_result_to_student"]),
            questions=[Question.from_json(q) for q in data.get("questions", [])],
            grade=data.get("grade"),
            score=data.get("score"),
            max_score=data.get("max_score"),
        )

    @property
    def is_finished(self) -> bool:
        return self.status in ("submitted", "timed_out", "annulled")


@dataclass(frozen=True)
class Grade:
    value: int
    title: str
    comment: str | None
    source_type: str
    created_at: str

    @classmethod
    def from_json(cls, data: dict) -> Grade:
        return cls(
            value=int(data["value"]),
            title=str(data["title"]),
            comment=data.get("comment"),
            source_type=str(data.get("source_type") or "manual"),
            created_at=str(data.get("created_at") or ""),
        )
