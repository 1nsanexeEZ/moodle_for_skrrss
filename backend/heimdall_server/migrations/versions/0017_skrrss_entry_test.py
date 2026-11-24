"""skrrss entry test for the two-part lesson

Первая часть занятия СКРРСС «Настройка Р-448ТН, С-диапазон, без КА»: короткий опубликованный тест
из трёх вопросов, который обучающиеся проходят до перехода к модемам. Тест ищется по заголовку и
повторно не создаётся.

Владельца у теста нет (в таблице tests нет teacher_id): тесты общие для всех преподавателей,
поэтому привязывать его к демо-учётке или к кому-то из преподавателей не нужно.

Откат удаляет тест вместе с вопросами и вариантами (ON DELETE CASCADE), но только если его ещё
ни разу не запускали. Запуски, попытки и ответы тоже удалились бы каскадом, а результаты обучающихся
терять при откате схемы нельзя — такой тест остаётся на месте (схема 0016 его спокойно хранит).

Revision ID: 0017
Revises: 0016
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENTRY_TEST_TITLE = "СКРРСС: входной контроль"
ENTRY_TEST_QUESTIONS = [
    {
        "type": "single",
        "text": "Столица России?",
        "options": [
            ("Москва", True),
            ("Санкт-Петербург", False),
            ("Новосибирск", False),
            ("Казань", False),
        ],
    },
    {
        "type": "number",
        "text": "Сколько пальцев на руке у человека?",
        "number_value": 5.0,
        "tolerance": 0.0,
        "tolerance_mode": "abs",
    },
    {
        "type": "single",
        "text": "Кто президент Российской Федерации?",
        "options": [
            ("Путин Владимир Владимирович", True),
            ("Медведев Дмитрий Анатольевич", False),
            ("Мишустин Михаил Владимирович", False),
            ("Ельцин Борис Николаевич", False),
        ],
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
test_sessions = sa.table(
    "test_sessions", sa.column("id", sa.Integer), sa.column("test_id", sa.Integer)
)


def upgrade() -> None:
    conn = op.get_bind()
    if conn.scalar(sa.select(tests.c.id).where(tests.c.title == ENTRY_TEST_TITLE)) is not None:
        return
    test_id = conn.scalar(
        tests.insert()
        .values(
            title=ENTRY_TEST_TITLE,
            description="Пробный тест перед настройкой станции Р-448ТН (С-диапазон, без КА).",
            time_limit_sec=300,
            shuffle_questions=True,
            shuffle_options=True,
            questions_per_attempt=None,
            show_result_to_student=True,
            pass_thresholds={"5": 90, "4": 75, "3": 60},
            status="published",
            discipline="skrrss",
        )
        .returning(tests.c.id)
    )
    for position, question in enumerate(ENTRY_TEST_QUESTIONS):
        question_id = conn.scalar(
            questions.insert()
            .values(
                test_id=test_id,
                position=position,
                type=question["type"],
                text=question["text"],
                points=1,
                accepted_answers=None,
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


def downgrade() -> None:
    conn = op.get_bind()
    # Запущенный хотя бы раз тест не трогаем: каскад унёс бы попытки и ответы обучающихся.
    launched = sa.exists().where(test_sessions.c.test_id == tests.c.id)
    conn.execute(tests.delete().where(tests.c.title == ENTRY_TEST_TITLE, ~launched))
