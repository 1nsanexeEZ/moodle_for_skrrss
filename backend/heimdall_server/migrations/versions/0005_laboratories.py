"""laboratory launches and student observations

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lab_launches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lab_key", sa.String(length=80), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name=op.f("fk_lab_launches_group_id_groups"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_launches")),
    )
    op.create_index(op.f("ix_lab_launches_group_id"), "lab_launches", ["group_id"], unique=False)
    op.create_table(
        "lab_pairs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("launch_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False),
        sa.Column("last_report_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["launch_id"],
            ["lab_launches.id"],
            name=op.f("fk_lab_pairs_launch_id_lab_launches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_pairs")),
        sa.UniqueConstraint("launch_id", "position", name=op.f("uq_lab_pairs_launch_id")),
    )
    op.create_index(op.f("ix_lab_pairs_launch_id"), "lab_pairs", ["launch_id"], unique=False)
    op.create_table(
        "lab_participants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pair_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["pair_id"],
            ["lab_pairs.id"],
            name=op.f("fk_lab_participants_pair_id_lab_pairs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_lab_participants_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_participants")),
        sa.UniqueConstraint("pair_id", "student_id", name=op.f("uq_lab_participants_pair_id")),
    )
    op.create_index(
        op.f("ix_lab_participants_pair_id"), "lab_participants", ["pair_id"], unique=False
    )
    op.create_index(
        op.f("ix_lab_participants_student_id"), "lab_participants", ["student_id"], unique=False
    )
    op.create_table(
        "lab_observations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pair_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["pair_id"],
            ["lab_pairs.id"],
            name=op.f("fk_lab_observations_pair_id_lab_pairs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_lab_observations_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_observations")),
    )
    op.create_index(
        op.f("ix_lab_observations_pair_id"), "lab_observations", ["pair_id"], unique=False
    )
    op.create_index(
        op.f("ix_lab_observations_student_id"), "lab_observations", ["student_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_lab_observations_student_id"), table_name="lab_observations")
    op.drop_index(op.f("ix_lab_observations_pair_id"), table_name="lab_observations")
    op.drop_table("lab_observations")
    op.drop_index(op.f("ix_lab_participants_student_id"), table_name="lab_participants")
    op.drop_index(op.f("ix_lab_participants_pair_id"), table_name="lab_participants")
    op.drop_table("lab_participants")
    op.drop_index(op.f("ix_lab_pairs_launch_id"), table_name="lab_pairs")
    op.drop_table("lab_pairs")
    op.drop_index(op.f("ix_lab_launches_group_id"), table_name="lab_launches")
    op.drop_table("lab_launches")
