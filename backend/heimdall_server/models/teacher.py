from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from heimdall_server.models.student import Student


class Teacher(CreatedAtMixin, Base):
    """Аккаунт преподавателя. В системе он ровно один — это гарантирует singleton-ограничение."""

    __tablename__ = "teacher"
    __table_args__ = (CheckConstraint("singleton", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    singleton: Mapped[bool] = mapped_column(default=True, server_default=true(), unique=True)
    login: Mapped[str] = mapped_column(String(50), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(255))

    sessions: Mapped[list["TeacherSession"]] = relationship(
        back_populates="teacher", cascade="all, delete-orphan", passive_deletes=True
    )


class TeacherSession(CreatedAtMixin, Base):
    __tablename__ = "teacher_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teacher.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    user_agent: Mapped[str | None] = mapped_column(String(300))
    ip: Mapped[str | None] = mapped_column(String(64))

    teacher: Mapped[Teacher] = relationship(back_populates="sessions")


class StudentAppSession(CreatedAtMixin, Base):
    __tablename__ = "student_app_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]

    student: Mapped["Student"] = relationship()
