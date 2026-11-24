"""student_netinfo: адрес, маска и шлюз компьютеров обучающихся для вкладки «Сеть обучающихся»

Приложение обучающегося после входа раз в минуту присылает адаптеры своего компьютера. Хранится
только последний снимок для каждого компьютера: ключ — ID компьютера из приложения (app/device.py).

Revision ID: 0032
Revises: 0031
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "student_netinfo",
        sa.Column("device_id", sa.String(length=100), nullable=False),
        sa.Column("device_name", sa.String(length=100), nullable=True),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("adapters", JSONB(), nullable=False),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_student_netinfo_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("device_id", name=op.f("pk_student_netinfo")),
    )
    op.create_index(
        op.f("ix_student_netinfo_student_id"), "student_netinfo", ["student_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_student_netinfo_student_id"), table_name="student_netinfo")
    op.drop_table("student_netinfo")
