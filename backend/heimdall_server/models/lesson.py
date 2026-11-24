from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from heimdall_server.models.student import Group


class PracticeLesson(CreatedAtMixin, Base):
    """ПРЗ: пара из нескольких рабочих мест, по которым обучающиеся ходят сменами.

    В каждой смене обучающиеся сидят на своих РМ: пишут тест по своему РМ, затем работают на нём, и
    преподаватель ставит оценку за РМ. Следующая смена сдвигает всех на следующее РМ по кругу
    (services/lessons.rotate). Тесты и запуски РМ ссылаются на ПРЗ и номер смены.
    """

    __tablename__ = "practice_lessons"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    # Режим подсказок по умолчанию для запусков РМ этого ПРЗ (services/hint_modes).
    hint_mode: Mapped[str] = mapped_column(String(20), default="training")
    # Рабочие места по порядку ротации: ключи занятий каталога (services/lab_catalog).
    lab_keys: Mapped[list[str]] = mapped_column(JSONB)
    # Тест по каждому РМ: {lab_key: test_id}; без ключа — тестирования по этому РМ нет.
    test_ids: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict)
    # Рассадка по сменам: [{lab_key: [student_id, …]}, …], последняя — текущая смена.
    rounds: Mapped[list[dict[str, list[int]]]] = mapped_column(JSONB)
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]

    group: Mapped["Group"] = relationship()

    @property
    def current_round(self) -> int:
        return len(self.rounds)
