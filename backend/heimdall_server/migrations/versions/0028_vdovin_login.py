"""test teacher account: new login and password

Тестовый профиль «Вдовин Александр Владимирович» получает логин `Vdovin` и новый пароль. Пароль в
репозитории не хранится — только его argon2id-хэш.

Если профиля `2026` нет или логин `Vdovin` уже занят, ничего не меняется. Откат возвращает прежние
логин и пароль профиля.

Revision ID: 0028
Revises: 0027
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_LOGIN = "2026"
OLD_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$m+ylSjvMzLE3vQklAH2GBA"
    "$5+j+25PGgxfM7mG4e6QuyVqR6bDiZ0YkC9wc+TKjPqk"
)
NEW_LOGIN = "Vdovin"
NEW_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$HVkpY5gHZyXLv6vYXc3u+w"
    "$f2M+wgcde47Hxmm0Pt+TdZkpSPmePY1lxwqeLKxfYU8"
)

teacher = sa.table(
    "teacher",
    sa.column("id", sa.Integer),
    sa.column("login", sa.String),
    sa.column("password_hash", sa.String),
)


def _switch(conn: sa.Connection, old: str, new: str, password_hash: str) -> None:
    if conn.scalar(sa.select(teacher.c.id).where(teacher.c.login == new)) is not None:
        return
    conn.execute(
        teacher.update()
        .where(teacher.c.login == old)
        .values(login=new, password_hash=password_hash)
    )


def upgrade() -> None:
    _switch(op.get_bind(), OLD_LOGIN, NEW_LOGIN, NEW_PASSWORD_HASH)


def downgrade() -> None:
    _switch(op.get_bind(), NEW_LOGIN, OLD_LOGIN, OLD_PASSWORD_HASH)
