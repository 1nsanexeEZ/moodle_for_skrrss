from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base, CreatedAtMixin

if TYPE_CHECKING:
    from heimdall_server.models.modem import LabModem
    from heimdall_server.models.student import Group, Student

JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


class LabLaunch(CreatedAtMixin, Base):
    __tablename__ = "lab_launches"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_key: Mapped[str] = mapped_column(String(80))
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    discipline: Mapped[str] = mapped_column(String(20), default="skrrss", server_default="skrrss")
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    # Параметры запуска, например {"translation_khz": 0} для лабораторной с модемами.
    settings: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE)
    # Сколько подсказок видит обучающийся: training, basic или control (services/hint_modes).
    hint_mode: Mapped[str] = mapped_column(
        String(20), default="training", server_default="training"
    )
    # Запуск РМ в составе ПРЗ и номер смены; None — отдельный запуск.
    lesson_id: Mapped[int | None] = mapped_column(
        ForeignKey("practice_lessons.id", ondelete="SET NULL"), index=True
    )
    lesson_round: Mapped[int | None]

    group: Mapped["Group"] = relationship()
    pairs: Mapped[list["LabPair"]] = relationship(
        back_populates="launch", cascade="all, delete-orphan", passive_deletes=True
    )


class LabPair(CreatedAtMixin, Base):
    __tablename__ = "lab_pairs"
    __table_args__ = (UniqueConstraint("launch_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    launch_id: Mapped[int] = mapped_column(
        ForeignKey("lab_launches.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="waiting")
    stage: Mapped[str] = mapped_column(String(40), default="waiting_for_client")
    last_report_at: Mapped[datetime | None]
    # Процент выполнения (лабораторные с модемами): текущий, лучший за запуск и когда впервые
    # достигнуто 100 %. progress — разбор по этапам (services/scpc_progress.PairProgress).
    progress_percent: Mapped[int] = mapped_column(default=0, server_default="0")
    best_percent: Mapped[int] = mapped_column(default=0, server_default="0")
    # Процент сразу после запуска: больше 0 — модемы не сбросили после прошлой группы.
    start_percent: Mapped[int] = mapped_column(default=0, server_default="0")
    completed_at: Mapped[datetime | None]
    progress: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE)
    # РМ № 1–3: номер частотного плана пары или группы — откуда подставились значения; None — № 1.
    # № 1 задан в коде, остальные — в таблице frequency_plans.
    frequency_plan: Mapped[int | None]
    # РМ № 1–3: задание пары или группы целиком, с правками преподавателя
    # (r448tn_progress.PairAssignment, rm2_progress.Rm2Assignment, rm3_progress.Rm3Assignment — по
    # занятию); None — план № 1.
    assignment: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE)

    launch: Mapped[LabLaunch] = relationship(back_populates="pairs")
    members: Mapped[list["LabParticipant"]] = relationship(
        back_populates="pair", cascade="all, delete-orphan", passive_deletes=True
    )
    observations: Mapped[list["LabObservation"]] = relationship(
        back_populates="pair", cascade="all, delete-orphan", passive_deletes=True
    )
    modems: Mapped[list["LabPairModem"]] = relationship(
        back_populates="pair",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="LabPairModem.position",
    )


class LabPairModem(CreatedAtMixin, Base):
    """Модем в паре лабораторной и студент, который на нём работает."""

    __tablename__ = "lab_pair_modems"
    __table_args__ = (UniqueConstraint("pair_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pair_id: Mapped[int] = mapped_column(ForeignKey("lab_pairs.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]  # 1 или 2: модем A и модем B; в группе РМ № 2 — места 1–4
    # Модем могут удалить из справочника — история запуска остаётся с названием.
    modem_id: Mapped[int | None] = mapped_column(
        ForeignKey("lab_modems.id", ondelete="SET NULL"), index=True
    )
    modem_title: Mapped[str] = mapped_column(String(60))
    student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL"), index=True
    )
    # Значение schemas.labs.ModemRole; у SCPC роли нет.
    role: Mapped[str | None] = mapped_column(String(20))
    # Номер сохранённой конфигурации на момент запуска: Save config после старта его увеличит.
    baseline_sequence: Mapped[int | None]
    # РМ № 3: компьютер, за которым настраивают этот модем (services/lab_seats). None — ещё никто.
    device_id: Mapped[str | None] = mapped_column(String(100))
    device_name: Mapped[str | None] = mapped_column(String(100))

    pair: Mapped[LabPair] = relationship(back_populates="modems")
    modem: Mapped["LabModem | None"] = relationship()
    student: Mapped["Student | None"] = relationship()


class LabParticipant(CreatedAtMixin, Base):
    __tablename__ = "lab_participants"
    __table_args__ = (UniqueConstraint("pair_id", "student_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pair_id: Mapped[int] = mapped_column(ForeignKey("lab_pairs.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    last_seen_at: Mapped[datetime | None]
    # Лабораторные с модемами: процент по проверкам модемов этого студента, текущий и лучший.
    progress_percent: Mapped[int] = mapped_column(default=0, server_default="0")
    best_percent: Mapped[int] = mapped_column(default=0, server_default="0")

    pair: Mapped[LabPair] = relationship(back_populates="members")
    student: Mapped["Student"] = relationship()


class LabObservation(CreatedAtMixin, Base):
    __tablename__ = "lab_observations"

    id: Mapped[int] = mapped_column(primary_key=True)
    pair_id: Mapped[int] = mapped_column(ForeignKey("lab_pairs.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict[str, object]] = mapped_column(JSON_TYPE)
    pair: Mapped[LabPair] = relationship(back_populates="observations")
    student: Mapped["Student"] = relationship()
