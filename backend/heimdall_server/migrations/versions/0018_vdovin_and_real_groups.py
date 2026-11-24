"""test teacher account and real groups 332 and 333

Тестовый профиль преподавателя «Вдовин Александр Владимирович» (логин `2026`) и настоящие
группы вместо демо: 332 (пока пустая) и 333 с обучающимися. Демо-обучающиеся миграции 0007 из группы
333 удаляются, демо-группа 334 — тоже, если в ней нет никого, кроме демо-обучающихся.

Повторно ничего не создаётся: аккаунт ищется по логину, группа — по названию, обучающийся — по ФИО
внутри группы. Пароль в репозитории не хранится — только его argon2id-хэш.

Откат удаляет тестовый аккаунт и группу 332, если в ней никого нет. Состав группы 333 остаётся:
результаты обучающихся при откате схемы терять нельзя.

Revision ID: 0018
Revises: 0017
"""

import random
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TEST_LOGIN = "2026"
TEST_FULL_NAME = "Вдовин Александр Владимирович"
TEST_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$m+ylSjvMzLE3vQklAH2GBA"
    "$5+j+25PGgxfM7mG4e6QuyVqR6bDiZ0YkC9wc+TKjPqk"
)

# Алфавит кодов студентов — тот же, что в services/codes.py.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 4

GROUPS = {
    "332": [],
    "333": [
        "Ахмяров Самат Рифатович",
        "Волков Иван Павлович",
        "Гуселетов Владислав Викторович",
        "Дуюн Илья Павлович",
        "Индык Тимофей Олегович",
        "Козлов Роман Александрович",
        "Лабутин Даниил Андреевич",
        "Ларионов Иван Алексеевич",
        "Луганский Александр Владимирович",
        "Маршев Дмитрий Дмитриевич",
        "Остриков Владислав Александрович",
        "Паршиков Роман Евгеньевич",
        "Пиминов Максим Андреевич",
        "Таран Егор Викторович",
        "Шварц Кирилл Денисович",
        "Шестаков Кирилл Алексеевич",
        "Шилов Владимир Дмитриевич",
        "Щукин Роман Александрович",
    ],
}

# Демо-обучающиеся миграции 0007 (группы 333 и 334).
DEMO_STUDENTS = {
    "Алексеев Дмитрий Сергеевич",
    "Белова Анна Игоревна",
    "Васильев Кирилл Андреевич",
    "Григорьева Полина Олеговна",
    "Ёлкин Артём Павлович",
    "Жуков Максим Викторович",
    "Зайцева Мария Дмитриевна",
    "Иванов Егор Алексеевич",
    "Ковалёв Никита Романович",
    "Лебедева София Михайловна",
    "Морозов Илья Денисович",
    "Новикова Виктория Андреевна",
    "Орлов Тимофей Ильич",
    "Павлова Дарья Сергеевна",
    "Романов Александр Евгеньевич",
    "Соколова Елизавета Кирилловна",
    "Тарасов Глеб Максимович",
    "Уварова Ксения Владимировна",
    "Фёдоров Матвей Артёмович",
    "Хабибуллин Тимур Ринатович",
    "Цветкова Алиса Николаевна",
    "Шестаков Роман Олегович",
}
DEMO_GROUP = "334"

teacher = sa.table(
    "teacher",
    sa.column("id", sa.Integer),
    sa.column("login", sa.String),
    sa.column("full_name", sa.String),
    sa.column("password_hash", sa.String),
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


def _full_name(row: sa.Row) -> str:
    return " ".join(p for p in (row.last_name, row.first_name, row.middle_name) if p)


def _group_students(conn: sa.Connection, group_id: int) -> list[sa.Row]:
    return list(
        conn.execute(
            sa.select(
                students.c.id, students.c.last_name, students.c.first_name, students.c.middle_name
            ).where(students.c.group_id == group_id)
        )
    )


def _seed_teacher(conn: sa.Connection) -> None:
    if conn.scalar(sa.select(teacher.c.id).where(teacher.c.login == TEST_LOGIN)) is None:
        conn.execute(
            teacher.insert().values(
                login=TEST_LOGIN, full_name=TEST_FULL_NAME, password_hash=TEST_PASSWORD_HASH
            )
        )


def _drop_demo_group(conn: sa.Connection) -> None:
    group_id = conn.scalar(sa.select(groups.c.id).where(groups.c.name == DEMO_GROUP))
    if group_id is None:
        return
    if all(_full_name(row) in DEMO_STUDENTS for row in _group_students(conn, group_id)):
        # Обучающиеся, их оценки и попытки удаляются каскадом.
        conn.execute(groups.delete().where(groups.c.id == group_id))


def _seed_groups(conn: sa.Connection, rng: random.Random) -> None:
    taken_codes = set(conn.scalars(sa.select(students.c.code)))
    for group_name, names in GROUPS.items():
        group_id = conn.scalar(sa.select(groups.c.id).where(groups.c.name == group_name))
        if group_id is None:
            group_id = conn.scalar(groups.insert().values(name=group_name).returning(groups.c.id))
        present = set()
        for row in _group_students(conn, group_id):
            name = _full_name(row)
            if name in DEMO_STUDENTS:
                conn.execute(students.delete().where(students.c.id == row.id))
            else:
                present.add(name)
        for full_name in names:
            if full_name in present:
                continue
            code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            while code in taken_codes:
                code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            taken_codes.add(code)
            last, first, middle = full_name.split()
            conn.execute(
                students.insert().values(
                    group_id=group_id,
                    last_name=last,
                    first_name=first,
                    middle_name=middle,
                    code=code,
                )
            )


def upgrade() -> None:
    conn = op.get_bind()
    _seed_teacher(conn)
    _drop_demo_group(conn)
    _seed_groups(conn, random.Random(2026))


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(teacher.delete().where(teacher.c.login == TEST_LOGIN))
    conn.execute(
        groups.delete().where(
            groups.c.name == "332",
            ~sa.exists().where(students.c.group_id == groups.c.id),
        )
    )
