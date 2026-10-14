"""demo teacher, groups, students, grades and test

Базовые данные для разработки и показа. Повторно существующие записи не создаются: аккаунт
ищется по логину, группы — по названию, тест — по заголовку.

Демо-аккаунт: логин `demo`, пароль `demo-pass-123`.

Revision ID: 0007
Revises: 0006
"""

import random
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEMO_LOGIN = "demo"
DEMO_FULL_NAME = "Смирнова Елена Викторовна"
# argon2id-хэш пароля «demo-pass-123»: миграция не зависит от кода приложения.
DEMO_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$0Q3BExiGgjK9lxPMHtaZvw"
    "$UTlJI92nsgn918xScZ/EvSOGLxSGbTzyDrHULGc2CTk"
)

# Алфавит кодов студентов — тот же, что в services/codes.py.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 4

GROUPS = {
    "333": [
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
    ],
    "334": [
        "Романов Александр Евгеньевич",
        "Соколова Елизавета Кирилловна",
        "Тарасов Глеб Максимович",
        "Уварова Ксения Владимировна",
        "Фёдоров Матвей Артёмович",
        "Хабибуллин Тимур Ринатович",
        "Цветкова Алиса Николаевна",
        "Шестаков Роман Олегович",
    ],
}

GRADE_TITLES = [
    "ЛР №1. Измерение КСВ антенны",
    "ЛР №2. Исследование АМ-сигнала",
    "Контрольная: распространение радиоволн",
]

DEMO_TEST_TITLE = "Основы радиосвязи"
DEMO_TEST_QUESTIONS = [
    {
        "type": "single",
        "text": "Что характеризует коэффициент стоячей волны (КСВ)?",
        "options": [
            ("Согласование антенны с фидером", True),
            ("Несущую частоту передатчика", False),
            ("Глубину модуляции", False),
            ("Девиацию частоты", False),
        ],
    },
    {
        "type": "multiple",
        "text": "Какие из перечисленных диапазонов относятся к коротким волнам (КВ)?",
        "options": [
            ("Диапазон 40 метров", True),
            ("Диапазон 20 метров", True),
            ("Диапазон 2 метра", False),
            ("Диапазон 80 метров", True),
        ],
    },
    {
        "type": "text",
        "text": "Как называется вид модуляции с изменением амплитуды несущей? (аббревиатура)",
        "accepted": ["АМ", "AM", "амплитудная модуляция"],
    },
    {
        "type": "number",
        "text": "Чему равна длина волны (в метрах) при частоте 100 МГц? Скорость света 3·10⁸ м/с.",
        "number_value": 3.0,
        "tolerance": 5.0,
        "tolerance_mode": "percent",
    },
    {
        "type": "single",
        "text": "Каким прибором измеряют мощность радиосигнала в тракте?",
        "options": [
            ("Ваттметр проходящей мощности", True),
            ("Частотомер", False),
            ("Осциллограф", False),
        ],
    },
]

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
grades = sa.table(
    "grades",
    sa.column("student_id", sa.Integer),
    sa.column("value", sa.SmallInteger),
    sa.column("source_type", sa.String),
    sa.column("title", sa.String),
)
tests = sa.table(
    "tests",
    sa.column("id", sa.Integer),
    sa.column("title", sa.String),
    sa.column("description", sa.Text),
    sa.column("time_limit_sec", sa.Integer),
    sa.column("shuffle_questions", sa.Boolean),
    sa.column("shuffle_options", sa.Boolean),
    sa.column("show_result_to_student", sa.Boolean),
    sa.column("pass_thresholds", JSONB),
    sa.column("status", sa.String),
)
questions = sa.table(
    "questions",
    sa.column("id", sa.Integer),
    sa.column("test_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("type", sa.String),
    sa.column("text", sa.Text),
    sa.column("points", sa.Integer),
    sa.column("accepted_answers", JSONB),
    sa.column("number_value", sa.Float),
    sa.column("tolerance", sa.Float),
    sa.column("tolerance_mode", sa.String),
)
question_options = sa.table(
    "question_options",
    sa.column("question_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("text", sa.Text),
    sa.column("is_correct", sa.Boolean),
)


def _seed_teacher(conn: sa.Connection) -> None:
    if conn.scalar(sa.select(teacher.c.id).where(teacher.c.login == DEMO_LOGIN)) is None:
        conn.execute(
            teacher.insert().values(
                login=DEMO_LOGIN, full_name=DEMO_FULL_NAME, password_hash=DEMO_PASSWORD_HASH
            )
        )


def _seed_groups(conn: sa.Connection, rng: random.Random) -> None:
    taken_codes = set(conn.scalars(sa.select(students.c.code)))
    for group_name, names in GROUPS.items():
        if conn.scalar(sa.select(groups.c.id).where(groups.c.name == group_name)) is not None:
            continue
        group_id = conn.scalar(groups.insert().values(name=group_name).returning(groups.c.id))
        for full_name in names:
            code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            while code in taken_codes:
                code = "".join(rng.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            taken_codes.add(code)
            last, first, middle = full_name.split()
            student_id = conn.scalar(
                students.insert()
                .values(
                    group_id=group_id,
                    last_name=last,
                    first_name=first,
                    middle_name=middle,
                    code=code,
                )
                .returning(students.c.id)
            )
            for title in GRADE_TITLES[: rng.randint(0, len(GRADE_TITLES))]:
                value = rng.choices([5, 4, 3, 2], weights=[4, 4, 2, 1])[0]
                conn.execute(
                    grades.insert().values(
                        student_id=student_id, value=value, source_type="manual", title=title
                    )
                )


def _seed_test(conn: sa.Connection) -> None:
    if conn.scalar(sa.select(tests.c.id).where(tests.c.title == DEMO_TEST_TITLE)) is not None:
        return
    test_id = conn.scalar(
        tests.insert()
        .values(
            title=DEMO_TEST_TITLE,
            description=(
                "Короткий тест по основам радиосвязи. Опубликован, можно запускать для группы."
            ),
            time_limit_sec=900,
            shuffle_questions=True,
            shuffle_options=True,
            show_result_to_student=True,
            pass_thresholds={"5": 90, "4": 75, "3": 60},
            status="published",
        )
        .returning(tests.c.id)
    )
    for position, question in enumerate(DEMO_TEST_QUESTIONS):
        question_id = conn.scalar(
            questions.insert()
            .values(
                test_id=test_id,
                position=position,
                type=question["type"],
                text=question["text"],
                points=1,
                accepted_answers=question.get("accepted"),
                number_value=question.get("number_value"),
                tolerance=question.get("tolerance"),
                tolerance_mode=question.get("tolerance_mode", "abs"),
            )
            .returning(questions.c.id)
        )
        for option_position, (text, is_correct) in enumerate(question.get("options", [])):
            conn.execute(
                question_options.insert().values(
                    question_id=question_id,
                    position=option_position,
                    text=text,
                    is_correct=is_correct,
                )
            )


def upgrade() -> None:
    conn = op.get_bind()
    _seed_teacher(conn)
    _seed_groups(conn, random.Random(333))
    _seed_test(conn)


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(tests.delete().where(tests.c.title == DEMO_TEST_TITLE))
    conn.execute(groups.delete().where(groups.c.name.in_(GROUPS)))
    conn.execute(teacher.delete().where(teacher.c.login == DEMO_LOGIN))
