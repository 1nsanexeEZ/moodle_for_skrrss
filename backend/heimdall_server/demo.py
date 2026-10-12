"""Демо-данные для разработки и показа: две группы, студенты и оценки.

Запуск: `uv run heimdall-server seed-demo`. Если аккаунта преподавателя ещё нет, создаётся
демо-аккаунт (логин и пароль — в backend/README.md).
"""

import random

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.models import Grade, Group, Student, Teacher
from heimdall_server.security import hash_password
from heimdall_server.services.codes import generate_unique_codes

DEMO_LOGIN = "demo"
DEMO_PASSWORD = "demo-pass-123"

GROUPS = {
    "333": [
        "Алексеев Дмитрий Сергеевич",
        "Белова Анна Игоревна",
        "Васильев Кирилл Андреевич",
        "Григорьева Полина Олеговна",
        "Ёлкин Артём Павлович",
        "Жуков Максим Викторович",
        "Зайцева Мария Дмитриевна",
        "Иванов Егор Алексеевич",
        "Ковалёв Никита Романович",
        "Лебедева София Михайловна",
        "Морозов Илья Денисович",
        "Новикова Виктория Андреевна",
        "Орлов Тимофей Ильич",
        "Павлова Дарья Сергеевна",
    ],
    "334": [
        "Романов Александр Евгеньевич",
        "Соколова Елизавета Кирилловна",
        "Тарасов Глеб Максимович",
        "Уварова Ксения Владимировна",
        "Фёдоров Матвей Артёмович",
        "Хабибуллин Тимур Ринатович",
        "Цветкова Алиса Николаевна",
        "Шестаков Роман Олегович",
    ],
}

GRADE_TITLES = [
    "ЛР №1. Измерение КСВ антенны",
    "ЛР №2. Исследование АМ-сигнала",
    "Контрольная: распространение радиоволн",
]


async def seed_demo(db: AsyncSession) -> str:
    rng = random.Random(333)
    messages: list[str] = []

    if not await db.scalar(select(func.count()).select_from(Teacher)):
        db.add(
            Teacher(
                login=DEMO_LOGIN,
                full_name="Смирнова Елена Викторовна",
                password_hash=hash_password(DEMO_PASSWORD),
            )
        )
        messages.append(f"создан демо-аккаунт преподавателя «{DEMO_LOGIN}»")

    for group_name, names in GROUPS.items():
        if await db.scalar(select(Group).where(Group.name == group_name)):
            messages.append(f"группа {group_name} уже есть — пропущена")
            continue
        group = Group(name=group_name)
        db.add(group)
        await db.flush()
        codes = await generate_unique_codes(db, len(names))
        for full_name, code in zip(names, codes, strict=True):
            last, first, middle = full_name.split()
            student = Student(
                group_id=group.id, last_name=last, first_name=first, middle_name=middle, code=code
            )
            db.add(student)
            await db.flush()
            for title in GRADE_TITLES[: rng.randint(0, len(GRADE_TITLES))]:
                value = rng.choices([5, 4, 3, 2], weights=[4, 4, 2, 1])[0]
                db.add(Grade(student_id=student.id, value=value, title=title))
        messages.append(f"группа {group_name}: {len(names)} студентов")

    await db.commit()
    return "; ".join(messages)
