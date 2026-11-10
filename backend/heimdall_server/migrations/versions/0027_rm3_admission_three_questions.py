"""rm3 admission test: three basic questions

Тест-допуск к РМ № 3 пока базовый, как у РМ № 1: 3 вопроса вместо 15 из миграции 0026. Полную базу
вопросов преподаватель загрузит позже.

Тест, который уже запускали или правили, не трогаем. Откат убранные вопросы не возвращает.

Revision ID: 0027
Revises: 0026
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RM3_KEY = "rm3"
SEEDED_QUESTIONS = 15
KEPT_QUESTIONS = (
    "Какие режимы профиля выбирают на модемах этого рабочего места?",
    (
        "Частота приёма прямого канала 11 350 000 кГц, Rx1 LO 10 000 000 кГц. "
        "Какова промежуточная частота?"
    ),
    "Настройки применены кнопкой Apply, но SaveConfig не выполнен. Что будет после перезагрузки?",
)

tests = sa.table("tests", sa.column("id", sa.Integer), sa.column("lab_key", sa.String))
questions = sa.table(
    "questions",
    sa.column("id", sa.Integer),
    sa.column("test_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("text", sa.Text),
)
test_sessions = sa.table("test_sessions", sa.column("test_id", sa.Integer))


def _keep_three_questions(conn: sa.Connection) -> None:
    test_id = conn.scalar(sa.select(tests.c.id).where(tests.c.lab_key == RM3_KEY))
    if test_id is None:
        return
    launched = conn.scalar(sa.select(sa.exists().where(test_sessions.c.test_id == test_id)))
    rows = conn.execute(
        sa.select(questions.c.id, questions.c.text).where(questions.c.test_id == test_id)
    ).all()
    kept = {row.text: row.id for row in rows if row.text in KEPT_QUESTIONS}
    if launched or len(rows) != SEEDED_QUESTIONS or len(kept) != len(KEPT_QUESTIONS):
        return
    conn.execute(
        questions.delete().where(
            questions.c.test_id == test_id, questions.c.id.not_in(list(kept.values()))
        )
    )
    for position, text in enumerate(KEPT_QUESTIONS):
        conn.execute(
            questions.update().where(questions.c.id == kept[text]).values(position=position)
        )


def upgrade() -> None:
    _keep_three_questions(op.get_bind())


def downgrade() -> None:
    pass
