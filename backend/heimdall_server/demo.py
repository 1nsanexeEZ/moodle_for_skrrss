"""Демо-данные для разработки и показа: две группы, студенты и оценки.

Запуск: `uv run heimdall-server seed-demo`. Если аккаунта преподавателя ещё нет, создаётся
демо-аккаунт (логин и пароль — в backend/README.md).
"""

import random

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.models import (
    Grade,
    Group,
    Question,
    QuestionOption,
    Student,
    Teacher,
    Test,
)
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

# Готовый тест для показа: уже опубликован, его можно сразу запустить для группы.
DEMO_TEST_TITLE = "Основы радиосвязи"
DEMO_TEST_QUESTIONS = [
    {
        "type": "single",
        "text": "Что характеризует коэффициент стоячей волны (КСВ)?",
        "options": [
            ("Согласование антенны с фидером", True),
            ("Несущую частоту передатчика", False),
            ("Глубину модуляции", False),
            ("Девиацию частоты", False),
        ],
    },
    {
        "type": "multiple",
        "text": "Какие из перечисленных диапазонов относятся к коротким волнам (КВ)?",
        "options": [
            ("Диапазон 40 метров", True),
            ("Диапазон 20 метров", True),
            ("Диапазон 2 метра", False),
            ("Диапазон 80 метров", True),
        ],
    },
    {
        "type": "text",
        "text": "Как называется вид модуляции с изменением амплитуды несущей? (аббревиатура)",
        "accepted": ["АМ", "AM", "амплитудная модуляция"],
    },
    {
        "type": "number",
        "text": "Чему равна длина волны (в метрах) при частоте 100 МГц? Скорость света 3·10⁸ м/с.",
        "number_value": 3.0,
        "tolerance": 5.0,
        "tolerance_mode": "percent",
    },
    {
        "type": "single",
        "text": "Каким прибором измеряют мощность радиосигнала в тракте?",
        "options": [
            ("Ваттметр проходящей мощности", True),
            ("Частотомер", False),
            ("Осциллограф", False),
        ],
    },
]


async def _seed_demo_test(db: AsyncSession) -> str | None:
    if await db.scalar(select(Test).where(Test.title == DEMO_TEST_TITLE)):
        return "демо-тест уже есть — пропущен"
    test = Test(
        title=DEMO_TEST_TITLE,
        description="Короткий тест по основам радиосвязи. Опубликован, можно запускать для группы.",
        time_limit_sec=900,
        shuffle_questions=True,
        shuffle_options=True,
        show_result_to_student=True,
        status="published",
        questions=[
            Question(
                position=position,
                type=q["type"],
                text=q["text"],
                points=1,
                accepted_answers=q.get("accepted"),
                number_value=q.get("number_value"),
                tolerance=q.get("tolerance"),
                tolerance_mode=q.get("tolerance_mode", "abs"),
                options=[
                    QuestionOption(position=i, text=text, is_correct=is_correct)
                    for i, (text, is_correct) in enumerate(q.get("options", []))
                ],
            )
            for position, q in enumerate(DEMO_TEST_QUESTIONS)
        ],
    )
    db.add(test)
    return f"создан демо-тест «{DEMO_TEST_TITLE}» ({len(DEMO_TEST_QUESTIONS)} вопросов)"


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

    if (test_message := await _seed_demo_test(db)) is not None:
        messages.append(test_message)

    await db.commit()
    return "; ".join(messages)
