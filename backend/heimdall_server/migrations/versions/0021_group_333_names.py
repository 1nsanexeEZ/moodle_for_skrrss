"""correct first names and patronymics in group 333

В миграции 0018 имена и отчества обучающихся группы 333 были восстановлены по инициалам наугад.
Здесь — настоящие ФИО. Обучающийся переименовывается на месте, поэтому код входа, оценки и попытки
остаются при нём. Переименовывается только тот, у кого ФИО всё ещё прежнее (из 0018).

Откат возвращает ФИО из 0018 — иначе повторный подъём 0018 добавил бы обучающихся заново.

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GROUP = "333"
# ФИО из 0018 → настоящее ФИО.
RENAMES = {
    "Гуселетов Владислав Викторович": "Гуселетов Владислав Витальевич",
    "Индык Тимофей Олегович": "Индык Тимур Олегович",
    "Козлов Роман Александрович": "Козлов Роман Андреевич",
    "Лабутин Даниил Андреевич": "Лабутин Даниил Алексеевич",
    "Ларионов Иван Алексеевич": "Ларионов Игорь Алексеевич",
    "Луганский Александр Владимирович": "Луганский Александр Вячеславович",
    "Маршев Дмитрий Дмитриевич": "Маршев Данил Дмитриевич",
    "Остриков Владислав Александрович": "Остриков Владислав Алексеевич",
    "Пиминов Максим Андреевич": "Пиминов Михаил Артёмович",
    "Таран Егор Викторович": "Таран Егор Владимирович",
    "Шестаков Кирилл Алексеевич": "Шестаков Климентий Андреевич",
    "Шилов Владимир Дмитриевич": "Шилов Вячеслав Денисович",
    "Щукин Роман Александрович": "Щукин Роман Андреевич",
}

groups = sa.table("groups", sa.column("id", sa.Integer), sa.column("name", sa.String))
students = sa.table(
    "students",
    sa.column("id", sa.Integer),
    sa.column("group_id", sa.Integer),
    sa.column("last_name", sa.String),
    sa.column("first_name", sa.String),
    sa.column("middle_name", sa.String),
)


def _rename(conn: sa.Connection, mapping: dict[str, str]) -> None:
    group_id = conn.scalar(sa.select(groups.c.id).where(groups.c.name == GROUP))
    if group_id is None:
        return
    for old, new in mapping.items():
        old_last, old_first, old_middle = old.split()
        new_last, new_first, new_middle = new.split()
        conn.execute(
            students.update()
            .where(
                students.c.group_id == group_id,
                students.c.last_name == old_last,
                students.c.first_name == old_first,
                students.c.middle_name == old_middle,
            )
            .values(last_name=new_last, first_name=new_first, middle_name=new_middle)
        )


def upgrade() -> None:
    _rename(op.get_bind(), RENAMES)


def downgrade() -> None:
    _rename(op.get_bind(), {new: old for old, new in RENAMES.items()})
