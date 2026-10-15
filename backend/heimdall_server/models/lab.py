from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from heimdall_server.models.base import Base, CreatedAtMixin

if TYPE_CHECKING:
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

    launch: Mapped[LabLaunch] = relationship(back_populates="pairs")
    members: Mapped[list["LabParticipant"]] = relationship(
        back_populates="pair", cascade="all, delete-orphan", passive_deletes=True
    )
    observations: Mapped[list["LabObservation"]] = relationship(
        back_populates="pair", cascade="all, delete-orphan", passive_deletes=True
    )


class LabParticipant(CreatedAtMixin, Base):
    __tablename__ = "lab_participants"
    __table_args__ = (UniqueConstraint("pair_id", "student_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pair_id: Mapped[int] = mapped_column(ForeignKey("lab_pairs.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    last_seen_at: Mapped[datetime | None]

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
