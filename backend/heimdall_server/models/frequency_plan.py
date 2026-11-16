from typing import Any

from sqlalchemy import JSON, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from heimdall_server.models.base import Base, CreatedAtMixin

JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


class FrequencyPlan(CreatedAtMixin, Base):
    """Дополнительный частотный план рабочего места, созданный преподавателем.

    План № 1 у каждого РМ свой и задан в коде (default_assignment в services/*_progress.py), в базе
    только планы с № 2. Задание пары хранится в ней целиком, поэтому правка или удаление плана
    идущие и прошедшие РМ не меняет.
    """

    __tablename__ = "frequency_plans"
    __table_args__ = (UniqueConstraint("topology", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Топология РМ: r448tn, p2mp (РМ № 2) или star (РМ № 3).
    topology: Mapped[str] = mapped_column(String(20))
    number: Mapped[int]
    # Значения плана: PairAssignment, Rm2Assignment или Rm3Assignment — по топологии.
    assignment: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE)
