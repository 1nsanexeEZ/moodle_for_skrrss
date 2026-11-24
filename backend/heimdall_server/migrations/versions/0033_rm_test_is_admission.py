"""one test per RM is its admission; six cadets of group 332

Перед каждым РМ обучающийся пишет тест по этому РМ, и этот тест — допуск к нему. Тестов по РМ должно
быть три, по одному на РМ. Допуском становятся тесты «проверка знаний» из 0030 (опубликованы, по 5
вопросов): им ставится `lab_key` своего РМ. Прежние допуски «РМ № N: входной контроль» (0019, 0026)
уходят в архив без `lab_key`: попытки и оценки по ним остаются, но допуск от них больше не зависит и
запустить их нельзя. Трогаются только тесты с этими названиями: свои тесты преподавателя остаются
как были.

В группу 332 (заведена пустой в 0018) добавляются шесть обучающихся, с которыми преподаватель быстро
планирует практическое занятие. Обучающийся с таким ФИО в группе уже есть — второй раз не заводится.
Коды — по тому же алфавиту, что в services/codes.py.

Откат возвращает прежние допуски (статус черновика у РМ № 2, как в 0019), снимает `lab_key` с тестов
«проверка знаний» и удаляет из группы 332 тех из шести, у кого нет ни оценок, ни попыток.

Revision ID: 0033
Revises: 0032
"""

import random
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# lab_key РМ → (новый допуск «проверка знаний», прежний допуск, его статус до этой миграции).
RM_TESTS = {
    "r448tn-c-band": (
        "РМ № 1. Точка-точка: проверка знаний",
        "РМ № 1: входной контроль",
        "published",
    ),
    "rm2": ("РМ № 2. Точка-многоточка: проверка знаний", "РМ № 2: входной контроль", "draft"),
    "rm3": ("РМ № 3. Звезда: проверка знаний", "РМ № 3: входной контроль", "published"),
}

GROUP = "332"
STUDENTS = (
    "Атаманчук Егор Игоревич",
    "Галиев Рафаэль Радикович",
    "Жиляева Валерия Алексеевна",
    "Максимова Виктория Вадимовна",
    "Тормышов Степан Сергеевич",
    "Шаройко Александр Сергеевич",
)
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 4

tests = sa.table(
    "tests",
    sa.column("id", sa.Integer),
    sa.column("title", sa.String),
    sa.column("status", sa.String),
    sa.column("lab_key", sa.String),
)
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


def _seed_students(conn: sa.Connection) -> None:
    group_id = conn.scalar(sa.select(groups.c.id).where(groups.c.name == GROUP))
    if group_id is None:
        group_id = conn.scalar(groups.insert().values(name=GROUP).returning(groups.c.id))
    rng = random.Random(332)
    taken = set(conn.scalars(sa.select(students.c.code)))
    for full_name in STUDENTS:
        last, first, middle = full_name.split()
        present = conn.scalar(
            sa.select(students.c.id).where(
                students.c.group_id == group_id,
                students.c.last_name == last,
                students.c.first_name == first,
                students.c.middle_name == middle,
            )
        )
        if present is not None:
            continue
        code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        while code in taken:
            code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        taken.add(code)
        conn.execute(
            students.insert().values(
                group_id=group_id, last_name=last, first_name=first, middle_name=middle, code=code
            )
        )


def upgrade() -> None:
    conn = op.get_bind()
    for lab_key, (new_title, old_title, _status) in RM_TESTS.items():
        conn.execute(
            tests.update()
            .where(tests.c.lab_key == lab_key, tests.c.title == old_title)
            .values(lab_key=None, status="archived")
        )
        conn.execute(
            tests.update()
            .where(tests.c.title == new_title, tests.c.lab_key.is_(None))
            .values(lab_key=lab_key)
        )
    _seed_students(conn)


def downgrade() -> None:
    conn = op.get_bind()
    for lab_key, (new_title, old_title, status) in RM_TESTS.items():
        conn.execute(
            tests.update()
            .where(tests.c.lab_key == lab_key, tests.c.title == new_title)
            .values(lab_key=None)
        )
        conn.execute(
            tests.update()
            .where(tests.c.title == old_title, tests.c.lab_key.is_(None))
            .values(lab_key=lab_key, status=status)
        )
    group_id = conn.scalar(sa.select(groups.c.id).where(groups.c.name == GROUP))
    if group_id is None:
        return
    for full_name in STUDENTS:
        last, first, middle = full_name.split()
        conn.execute(
            students.delete().where(
                students.c.group_id == group_id,
                students.c.last_name == last,
                students.c.first_name == first,
                students.c.middle_name == middle,
                ~sa.exists().where(grades.c.student_id == students.c.id),
                ~sa.exists().where(attempts.c.student_id == students.c.id),
            )
        )
