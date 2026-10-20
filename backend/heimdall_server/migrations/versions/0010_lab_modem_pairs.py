"""modem pairs and progress for laboratory launches

Лабораторная с модемами: в паре два модема из справочника, на каждом — студент. Сервер сам
опрашивает модемы и хранит у пары процент выполнения и разбор по этапам. У запуска появляются
параметры (сдвиг частоты, если связь идёт через спутник).

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lab_launches",
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "lab_pairs",
        sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "lab_pairs", sa.Column("best_percent", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("lab_pairs", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "lab_pairs",
        sa.Column("progress", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_table(
        "lab_pair_modems",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pair_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("modem_id", sa.Integer(), nullable=True),
        sa.Column("modem_title", sa.String(length=60), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.Column("baseline_sequence", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["pair_id"],
            ["lab_pairs.id"],
            name=op.f("fk_lab_pair_modems_pair_id_lab_pairs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["modem_id"],
            ["lab_modems.id"],
            name=op.f("fk_lab_pair_modems_modem_id_lab_modems"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_lab_pair_modems_student_id_students"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_pair_modems")),
        sa.UniqueConstraint("pair_id", "position", name=op.f("uq_lab_pair_modems_pair_id")),
    )
    op.create_index(
        op.f("ix_lab_pair_modems_pair_id"), "lab_pair_modems", ["pair_id"], unique=False
    )
    op.create_index(
        op.f("ix_lab_pair_modems_modem_id"), "lab_pair_modems", ["modem_id"], unique=False
    )
    op.create_index(
        op.f("ix_lab_pair_modems_student_id"), "lab_pair_modems", ["student_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("lab_pair_modems")
    op.drop_column("lab_pairs", "progress")
    op.drop_column("lab_pairs", "completed_at")
    op.drop_column("lab_pairs", "best_percent")
    op.drop_column("lab_pairs", "progress_percent")
    op.drop_column("lab_launches", "settings")
