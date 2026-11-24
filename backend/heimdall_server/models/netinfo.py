from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base

if TYPE_CHECKING:
    from heimdall_server.models.student import Student

JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


class StudentNetInfo(Base):
    """Адрес, маска и шлюз адаптеров компьютера обучающегося: последнее, что прислало приложение.

    Одна строка на компьютер: приложение присылает снимок раз в минуту и он перезаписывается.
    """

    __tablename__ = "student_netinfo"

    device_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    device_name: Mapped[str | None] = mapped_column(String(100))
    # Кто вошёл на этом компьютере последним.
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    # [{"adapter", "address", "mask", "gateway"}] — schemas.netinfo.NetAdapter.
    adapters: Mapped[list[dict[str, Any]]] = mapped_column(JSON_TYPE)
    reported_at: Mapped[datetime]

    student: Mapped["Student"] = relationship()
