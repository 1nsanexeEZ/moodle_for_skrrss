"""admission tests for practical lessons (РМ)

К практическому занятию (РМ) допускаются только студенты, сдавшие его тест-допуск на 3 и выше.
Тест-допуск — тест с `lab_key` занятия из services/lab_catalog.

- Входной тест СКРРСС из миграции 0017 становится допуском к РМ № 1 и называется
  «РМ № 1: входной контроль» (если преподаватель его ещё не переименовал).
- Для заготовки РМ № 2 создаётся черновик «РМ № 2: входной контроль»: вопросы-заготовки
  преподаватель заменит и опубликует, когда появится само занятие.

Откат убирает колонку, возвращает прежнее название теста РМ № 1 и удаляет черновик РМ № 2, если
его ещё не запускали.

Revision ID: 0019
Revises: 0018
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RM1_KEY = "r448tn-c-band"
RM1_OLD_TITLE = "СКРРСС: входной контроль"
RM1_TITLE = "РМ № 1: входной контроль"

RM2_KEY = "rm2"
RM2_TITLE = "РМ № 2: входной контроль"
RM2_QUESTIONS = [
    {
        "text": "Заготовка вопроса к РМ № 2: замените текст и варианты перед публикацией.",
        "options": [("Правильный вариант", True), ("Неправильный вариант", False)],
    },
]

tests = sa.table(
    "tests",
    sa.column("id", sa.Integer),
    sa.column("title", sa.String),
    sa.column("description", sa.Text),
    sa.column("time_limit_sec", sa.Integer),
    sa.column("shuffle_questions", sa.Boolean),
    sa.column("shuffle_options", sa.Boolean),
    sa.column("questions_per_attempt", sa.Integer),
    sa.column("show_result_to_student", sa.Boolean),
    sa.column("pass_thresholds", JSONB),
    sa.column("status", sa.String),
    sa.column("discipline", sa.String),
    sa.column("lab_key", sa.String),
)
questions = sa.table(
    "questions",
    sa.column("id", sa.Integer),
    sa.column("test_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("type", sa.String),
    sa.column("text", sa.Text),
    sa.column("points", sa.Integer),
    sa.column("tolerance_mode", sa.String),
)
question_options = sa.table(
    "question_options",
    sa.column("question_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("text", sa.Text),
    sa.column("is_correct", sa.Boolean),
)
test_sessions = sa.table(
    "test_sessions", sa.column("id", sa.Integer), sa.column("test_id", sa.Integer)
)


def _link_rm1(conn: sa.Connection) -> None:
    if conn.scalar(sa.select(tests.c.id).where(tests.c.lab_key == RM1_KEY)) is not None:
        return
    conn.execute(
        tests.update()
        .where(tests.c.title == RM1_OLD_TITLE)
        .values(title=RM1_TITLE, lab_key=RM1_KEY)
    )


def _seed_rm2(conn: sa.Connection) -> None:
    if conn.scalar(sa.select(tests.c.id).where(tests.c.lab_key == RM2_KEY)) is not None:
        return
    test_id = conn.scalar(
        tests.insert()
        .values(
            title=RM2_TITLE,
            description="Тест-допуск к РМ № 2. Заготовка: вопросы появятся вместе с занятием.",
            time_limit_sec=300,
            shuffle_questions=True,
            shuffle_options=True,
            questions_per_attempt=None,
            show_result_to_student=True,
            pass_thresholds={"5": 90, "4": 75, "3": 60},
            status="draft",
            discipline="skrrss",
            lab_key=RM2_KEY,
        )
        .returning(tests.c.id)
    )
    for position, question in enumerate(RM2_QUESTIONS):
        question_id = conn.scalar(
            questions.insert()
            .values(
                test_id=test_id,
                position=position,
                type="single",
                text=question["text"],
                points=1,
                tolerance_mode="abs",
            )
            .returning(questions.c.id)
        )
        for option_position, (text, is_correct) in enumerate(question["options"]):
            conn.execute(
                question_options.insert().values(
                    question_id=question_id,
                    position=option_position,
                    text=text,
                    is_correct=is_correct,
                )
            )


def upgrade() -> None:
    op.add_column("tests", sa.Column("lab_key", sa.String(length=80), nullable=True))
    op.create_index(op.f("ix_tests_lab_key"), "tests", ["lab_key"])
    conn = op.get_bind()
    _link_rm1(conn)
    _seed_rm2(conn)


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        tests.delete().where(
            tests.c.lab_key == RM2_KEY,
            tests.c.title == RM2_TITLE,
            ~sa.exists().where(test_sessions.c.test_id == tests.c.id),
        )
    )
    conn.execute(
        tests.update()
        .where(tests.c.lab_key == RM1_KEY, tests.c.title == RM1_TITLE)
        .values(title=RM1_OLD_TITLE)
    )
    op.drop_index(op.f("ix_tests_lab_key"), table_name="tests")
    op.drop_column("tests", "lab_key")
