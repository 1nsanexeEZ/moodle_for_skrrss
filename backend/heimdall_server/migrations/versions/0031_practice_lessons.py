"""practice lessons (ПРЗ), hint modes of lab launches, test sessions for chosen students

ПРЗ — пара из нескольких РМ: обучающиеся рассаживаются по РМ, пишут тест по своему РМ, работают на
нём, затем меняются местами по кругу. Таблица practice_lessons хранит РМ, тесты по ним и рассадку
по сменам; запуски РМ и тестов ссылаются на ПРЗ и номер смены (ON DELETE SET NULL: оценки и
результаты остаются, даже если ПРЗ удалят).

У запуска РМ появляется режим подсказок: training (все подсказки), basic (краткая выжимка шагов) и
control (только задание). Старые запуски получают training — так они и шли.

У запуска теста появляется список обучающихся, кому он доступен: NULL — всей группе, как раньше.

Revision ID: 0031
Revises: 0030
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "practice_lessons",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("hint_mode", sa.String(length=20), nullable=False),
        sa.Column("lab_keys", JSONB(), nullable=False),
        sa.Column("test_ids", JSONB(), nullable=False),
        sa.Column("rounds", JSONB(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["groups.id"],
            name=op.f("fk_practice_lessons_group_id_groups"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_practice_lessons")),
    )
    op.create_index(
        op.f("ix_practice_lessons_group_id"), "practice_lessons", ["group_id"], unique=False
    )

    op.add_column(
        "lab_launches",
        sa.Column("hint_mode", sa.String(length=20), server_default="training", nullable=False),
    )
    for table in ("lab_launches", "test_sessions"):
        op.add_column(table, sa.Column("lesson_id", sa.Integer(), nullable=True))
        op.add_column(table, sa.Column("lesson_round", sa.Integer(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_lesson_id_practice_lessons"),
            table,
            "practice_lessons",
            ["lesson_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_index(op.f(f"ix_{table}_lesson_id"), table, ["lesson_id"], unique=False)
    op.add_column("test_sessions", sa.Column("student_ids", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("test_sessions", "student_ids")
    for table in ("lab_launches", "test_sessions"):
        op.drop_index(op.f(f"ix_{table}_lesson_id"), table_name=table)
        op.drop_constraint(
            op.f(f"fk_{table}_lesson_id_practice_lessons"), table, type_="foreignkey"
        )
        op.drop_column(table, "lesson_round")
        op.drop_column(table, "lesson_id")
    op.drop_column("lab_launches", "hint_mode")
    op.drop_index(op.f("ix_practice_lessons_group_id"), table_name="practice_lessons")
    op.drop_table("practice_lessons")
