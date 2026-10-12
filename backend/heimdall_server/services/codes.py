"""Коды-пароли студентов: 4 символа без похожих друг на друга знаков (нет 0/O, 1/I/L)."""

import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.models import Student

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 4

# Кириллические буквы, которые выглядят как латинские: студент может ввести код в русской раскладке.
_CYRILLIC_LOOKALIKES = str.maketrans("АВЕКМНОРСТУХ", "ABEKMHOPCTYX")


def generate_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(raw: str) -> str:
    return raw.strip().upper().translate(_CYRILLIC_LOOKALIKES)


async def generate_unique_codes(db: AsyncSession, count: int) -> list[str]:
    """Коды, которых ещё нет в БД и которые не повторяются между собой."""
    taken = set(await db.scalars(select(Student.code)))
    codes: list[str] = []
    while len(codes) < count:
        code = generate_code()
        if code not in taken:
            taken.add(code)
            codes.append(code)
    return codes
