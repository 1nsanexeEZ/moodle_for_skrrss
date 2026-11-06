"""test account 2026 is an administrator, demo account is removed

Профиль «Вдовин Александр Владимирович» (логин `2026`, миграция 0018) получает права
администратора. Демо-аккаунт `demo` из миграции 0007 удаляется вместе с его сессиями: его пароль
опубликован, а на сервере он больше не нужен. Остальные администраторы остаются как есть.

На новом сервере администратор теперь уже есть (`2026`), поэтому зарегистрированный первым
преподаватель администратором сам не становится — права ему выдаёт `2026`.

Откат возвращает демо-аккаунт (не администратор); права `2026` не трогает.

Revision ID: 0020
Revises: 0019
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADMIN_LOGIN = "2026"
DEMO_LOGIN = "demo"
DEMO_FULL_NAME = "Смирнова Елена Викторовна"
# Тот же хэш, что в миграции 0007 (пароль «demo-pass-123»).
DEMO_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$0Q3BExiGgjK9lxPMHtaZvw"
    "$UTlJI92nsgn918xScZ/EvSOGLxSGbTzyDrHULGc2CTk"
)

teacher = sa.table(
    "teacher",
    sa.column("id", sa.Integer),
    sa.column("login", sa.String),
    sa.column("full_name", sa.String),
    sa.column("password_hash", sa.String),
    sa.column("is_admin", sa.Boolean),
)


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(teacher.update().where(teacher.c.login == ADMIN_LOGIN).values(is_admin=True))
    # Сессии удаляются каскадом (ON DELETE CASCADE).
    conn.execute(teacher.delete().where(teacher.c.login == DEMO_LOGIN))


def downgrade() -> None:
    conn = op.get_bind()
    if conn.scalar(sa.select(teacher.c.id).where(teacher.c.login == DEMO_LOGIN)) is None:
        conn.execute(
            teacher.insert().values(
                login=DEMO_LOGIN,
                full_name=DEMO_FULL_NAME,
                password_hash=DEMO_PASSWORD_HASH,
                is_admin=False,
            )
        )
