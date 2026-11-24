"""full roster of group 332

Полный список группы 332: к шести обучающимся из 0033 добавляются остальные тринадцать.
Обучающийся с таким ФИО в группе уже есть — второй раз не заводится, его код, оценки и попытки
остаются. Коды — по тому же алфавиту, что в services/codes.py.

Быстрое практическое занятие с главной по-прежнему рассаживает только шесть обучающихся из 0033
(teacher-web/src/features/lessons/quickLessons.ts).

Откат удаляет из группы тех из тринадцати, у кого нет ни оценок, ни попыток.

Revision ID: 0034
Revises: 0033
"""

import random
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GROUP = "332"
STUDENTS = (
    "Атмачиди Дмитрий Панаётович",
    "Горшков Егор Денисович",
    "Донченко Даниил Андреевич",
    "Ермаков Валерий Владимирович",
    "Зозуля Дарья Александровна",
    "Кушнарев Денис Александрович",
    "Неизвестный Владислав Юрьевич",
    "Поляков Георгий Николаевич",
    "Рыбкин Тимофей Алексеевич",
    "Самойлов Александр Денисович",
    "Соин Кирилл Павлович",
    "Суханова Ксения Валерьевна",
    "Шапаков Климентий Эдуардович",
)
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 4

groups = sa.table("groups", sa.column("id", sa.Integer), sa.column("name", sa.String))
students = sa.table(
    "students",
    sa.column("id", sa.Integer),
    sa.column("group_id", sa.Integer),
    sa.column("last_name", sa.String),
    sa.column("first_name", sa.String),
    sa.column("middle_name", sa.String),
    sa.column("code", sa.String),
)
grades = sa.table("grades", sa.column("student_id", sa.Integer))
attempts = sa.table("attempts", sa.column("student_id", sa.Integer))


def _same_name(full_name: str) -> sa.ColumnElement[bool]:
    last, first, middle = full_name.split()
    return sa.and_(
        students.c.last_name == last,
        students.c.first_name == first,
        students.c.middle_name == middle,
    )


def upgrade() -> None:
    conn = op.get_bind()
    group_id = conn.scalar(sa.select(groups.c.id).where(groups.c.name == GROUP))
    if group_id is None:
        group_id = conn.scalar(groups.insert().values(name=GROUP).returning(groups.c.id))
    rng = random.Random(3320)
    taken = set(conn.scalars(sa.select(students.c.code)))
    for full_name in STUDENTS:
        present = conn.scalar(
            sa.select(students.c.id).where(students.c.group_id == group_id, _same_name(full_name))
        )
        if present is not None:
            continue
        code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        while code in taken:
            code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        taken.add(code)
        last, first, middle = full_name.split()
        conn.execute(
            students.insert().values(
                group_id=group_id, last_name=last, first_name=first, middle_name=middle, code=code
            )
        )


def downgrade() -> None:
    conn = op.get_bind()
    group_id = conn.scalar(sa.select(groups.c.id).where(groups.c.name == GROUP))
    if group_id is None:
        return
    for full_name in STUDENTS:
        conn.execute(
            students.delete().where(
                students.c.group_id == group_id,
                _same_name(full_name),
                ~sa.exists().where(grades.c.student_id == students.c.id),
                ~sa.exists().where(attempts.c.student_id == students.c.id),
            )
        )
