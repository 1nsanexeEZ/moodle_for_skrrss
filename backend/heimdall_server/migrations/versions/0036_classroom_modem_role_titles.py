"""classroom modem titles with role names

Роли РМ № 2 и РМ № 3 называются как в веб-интерфейсе модема (решение пользователя 2026-11-15):
центр РМ № 2 — DAMA Hub, inroute — DAMA Inroute, станции — DAMA Station № 1 и № 2; центр РМ № 3 —
HUB, станции — Star Station № 1–3. Префикс «РМ № N · » остаётся: по нему services/modem_groups
собирает модемы по рабочим местам. Модемы РМ № 1 не переименовываются.

Меняется только запись с прежним названием из 0029 на том же адресе: модем, который преподаватель
переименовал сам, не трогаем. Идущие и прошлые запуски хранят название в строке пары — у них
остаётся прежнее.

Revision ID: 0036
Revises: 0035
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Адрес, название из 0029, новое название.
RENAMES: tuple[tuple[str, str, str], ...] = (
    ("10.10.10.103", "РМ № 2 · станция № 1", "РМ № 2 · DAMA Station № 1"),
    ("10.10.10.104", "РМ № 2 · станция № 2", "РМ № 2 · DAMA Station № 2"),
    ("10.10.10.105", "РМ № 2 · центр", "РМ № 2 · DAMA Hub"),
    ("10.10.10.110", "РМ № 2 · inroute", "РМ № 2 · DAMA Inroute"),
    ("10.10.10.106", "РМ № 3 · станция № 1", "РМ № 3 · Star Station № 1"),
    ("10.10.10.107", "РМ № 3 · станция № 2", "РМ № 3 · Star Station № 2"),
    ("10.10.10.108", "РМ № 3 · станция № 3", "РМ № 3 · Star Station № 3"),
    ("10.10.10.109", "РМ № 3 · центр", "РМ № 3 · HUB"),
)

lab_modems = sa.table(
    "lab_modems",
    sa.column("title", sa.String),
    sa.column("address", sa.String),
)


def _rename(pairs: Sequence[tuple[str, str, str]]) -> None:
    conn = op.get_bind()
    for address, old, new in pairs:
        conn.execute(
            lab_modems.update()
            .where(lab_modems.c.address == address, lab_modems.c.title == old)
            .values(title=new)
        )


def upgrade() -> None:
    _rename(RENAMES)


def downgrade() -> None:
    _rename([(address, new, old) for address, old, new in RENAMES])
