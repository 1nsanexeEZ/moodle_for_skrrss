"""Методички: учебные файлы, которые преподаватель загружает, а обучающиеся скачивают.

Файл лежит в самой БД, а не на диске: он попадает в те же транзакции и в резервную копию.
Содержимое `deferred`: списки и проверки доступа не вытягивают мегабайты из базы — скачивание
запрашивает его явно (`undefer`).
"""

from sqlalchemy import ForeignKey, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base, CreatedAtMixin
from heimdall_server.models.teacher import Teacher


class Material(CreatedAtMixin, Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    discipline: Mapped[str] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    # Рабочее место (ключ занятия из lab_catalog), к которому относится методичка: обучающийся видит
    # её в задании этого РМ. None — общая методичка дисциплины.
    lab_key: Mapped[str | None] = mapped_column(String(40), index=True)
    # Исходное имя файла: только для показа и для имени при скачивании.
    filename: Mapped[str] = mapped_column(String(255))
    # Определяется сервером по расширению, а не берётся из запроса (services/materials.py).
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    # Преподаватель может исчезнуть, а методичка должна остаться.
    uploaded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("teacher.id", ondelete="SET NULL")
    )

    uploaded_by: Mapped[Teacher | None] = relationship(lazy="joined")

    @property
    def uploaded_by_name(self) -> str | None:
        return self.uploaded_by.full_name if self.uploaded_by else None
