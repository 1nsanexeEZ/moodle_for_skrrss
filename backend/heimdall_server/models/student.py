from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base, CreatedAtMixin


class Group(CreatedAtMixin, Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)

    students: Mapped[list["Student"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", passive_deletes=True
    )


class Student(CreatedAtMixin, Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    last_name: Mapped[str] = mapped_column(String(100))
    first_name: Mapped[str] = mapped_column(String(100))
    middle_name: Mapped[str | None] = mapped_column(String(100))
    # Код-пароль для входа в приложение студента (4 символа, см. services/codes.py)
    code: Mapped[str] = mapped_column(String(4), unique=True)

    group: Mapped[Group] = relationship(back_populates="students")
    grades: Mapped[list["Grade"]] = relationship(
        back_populates="student", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def full_name(self) -> str:
        return " ".join(p for p in (self.last_name, self.first_name, self.middle_name) if p)

    @property
    def short_name(self) -> str:
        """«Иванов И.И.»"""
        initials = "".join(
            p if p.endswith(".") else f"{p[0]}." for p in (self.first_name, self.middle_name) if p
        )
        return f"{self.last_name} {initials}".strip()


class Grade(CreatedAtMixin, Base):
    """Оценка 2–5: выставлена вручную или получена за тест / лабораторную."""

    __tablename__ = "grades"
    __table_args__ = (CheckConstraint("value BETWEEN 2 AND 5", name="value_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    value: Mapped[int] = mapped_column(SmallInteger)
    source_type: Mapped[str] = mapped_column(String(20), default="manual")
    source_id: Mapped[int | None]
    title: Mapped[str] = mapped_column(String(200))
    comment: Mapped[str | None] = mapped_column(Text)

    student: Mapped[Student] = relationship(back_populates="grades")
