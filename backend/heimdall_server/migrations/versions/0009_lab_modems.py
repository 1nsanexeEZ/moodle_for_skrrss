"""lab modems directory polled by the server

Справочник модемов аудитории: название, адрес веб-интерфейса, серийный номер и последний
снимок состояния и настроек, который сервер получил опросом.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lab_modems",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=60), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("serial_number", sa.String(length=20), nullable=True),
        sa.Column("model", sa.String(length=40), nullable=True),
        sa.Column("software_version", sa.String(length=40), nullable=True),
        sa.Column("status", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("config_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("wrong_device", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_modems")),
        sa.UniqueConstraint("address", name=op.f("uq_lab_modems_address")),
        sa.UniqueConstraint("title", name=op.f("uq_lab_modems_title")),
    )


def downgrade() -> None:
    op.drop_table("lab_modems")
