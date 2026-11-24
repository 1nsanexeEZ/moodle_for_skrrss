"""classroom modems in the new management network 10.10.10.0/24

Модемы аудитории переехали в управляющую сеть 10.10.10.0/24, прежние записи справочника больше не
отвечают. Миграция убирает их и заводит десять модемов рабочих мест в порядке раскладки аудитории
слева направо: РМ № 1 (точка-точка), РМ № 2 (точка-многоточка), РМ № 3 (звезда). Компьютеры
обучающихся стоят там же, 10.10.10.151–159 слева направо.

Название — «РМ № N · роль», роли называются как в коде (r448tn_progress, rm2_progress,
rm3_progress): по нему кабинет раскладывает модемы по рабочим местам и ролям
(services/modem_groups). Станция № 1 РМ № 1 — левый модем, № 2 — правый; центр РМ № 3 на схеме
справа. Inroute РМ № 2 по адресу последний (.110), но в списке стоит рядом с центром.

Список справочника сортируется по id, поэтому порядок задаёт порядок вставки. Если в справочнике
уже ровно эти модемы в этом порядке (миграцию применили повторно), ничего не меняется. Иначе
справочник очищается целиком и модемы заводятся заново: так id идут по раскладке, даже если
преподаватель успел завести часть новых модемов руками (их SN сервер узнает при первом опросе).

Внешние ключи. На lab_modems ссылается только lab_pair_modems.modem_id с ON DELETE SET NULL, а
название модема хранится в строке пары (modem_title). Поэтому удаление не падает, а прошлые и идущие
занятия сохраняют свои группы с названиями старых модемов, только без живой ссылки: на мониторе у
такого модема нет адреса и состояния, «Как в прошлый раз» пропускает пары без модема. Модем
занятия, которое идёт прямо сейчас, тоже отвязывается: старого модема в сети всё равно нет, а
новые модемы такое занятие не держит — их можно сразу взять в новое.

Откат удаляет только модемы этой миграции (название и адрес совпадают), старые не возвращаются.

Revision ID: 0029
Revises: 0028
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (название, адрес веб-интерфейса) в порядке раскладки аудитории слева направо.
CLASSROOM_MODEMS: tuple[tuple[str, str], ...] = (
    ("РМ № 1 · станция № 1", "10.10.10.101"),
    ("РМ № 1 · станция № 2", "10.10.10.102"),
    ("РМ № 2 · станция № 1", "10.10.10.103"),
    ("РМ № 2 · станция № 2", "10.10.10.104"),
    ("РМ № 2 · центр", "10.10.10.105"),
    ("РМ № 2 · inroute", "10.10.10.110"),
    ("РМ № 3 · станция № 1", "10.10.10.106"),
    ("РМ № 3 · станция № 2", "10.10.10.107"),
    ("РМ № 3 · станция № 3", "10.10.10.108"),
    ("РМ № 3 · центр", "10.10.10.109"),
)

lab_modems = sa.table(
    "lab_modems",
    sa.column("id", sa.Integer),
    sa.column("title", sa.String),
    sa.column("address", sa.String),
)


def _replace_modems(conn: sa.Connection) -> None:
    rows = conn.execute(
        sa.select(lab_modems.c.title, lab_modems.c.address).order_by(lab_modems.c.id)
    ).all()
    if [tuple(row) for row in rows] == list(CLASSROOM_MODEMS):
        return
    # lab_pair_modems.modem_id → NULL (ON DELETE SET NULL), история хранит modem_title.
    conn.execute(lab_modems.delete())
    for title, address in CLASSROOM_MODEMS:
        conn.execute(lab_modems.insert().values(title=title, address=address))


def _remove_modems(conn: sa.Connection) -> None:
    for title, address in CLASSROOM_MODEMS:
        conn.execute(
            lab_modems.delete().where(lab_modems.c.title == title, lab_modems.c.address == address)
        )


def upgrade() -> None:
    _replace_modems(op.get_bind())


def downgrade() -> None:
    _remove_modems(op.get_bind())
