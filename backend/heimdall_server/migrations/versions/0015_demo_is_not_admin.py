"""demo account is never an administrator

Пароль демо-аккаунта из миграции 0007 опубликован в README, а администратор скачивает копию
базы с хешами паролей. Миграция 0013 назначила администратором самый ранний аккаунт — на
сервере с демо-данными это `demo`. Права переходят к самому раннему настоящему аккаунту.

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE teacher SET is_admin = false WHERE login = 'demo'")
    op.execute(
        """
        UPDATE teacher SET is_admin = true
        WHERE id = (SELECT MIN(id) FROM teacher WHERE login <> 'demo')
          AND NOT EXISTS (SELECT 1 FROM teacher WHERE is_admin)
        """
    )


def downgrade() -> None:
    pass
