"""entry tests for RM 1, RM 2 and RM 3 from the methodologist's question list

Входное тестирование перед каждым РМ — вопросы из документа «Тесты в Heimdall»: по 5 вопросов на
РМ № 1 «точка-точка», РМ № 2 «точка-многоточка» и РМ № 3 «звезда». Тексты и верные ответы — как в
документе, поправлены только опечатки (Seite setup, «абонетнстких», «помехоустйчивого»,
«работаем»). Пометки «(один ответ)» / «(несколько ответов)» стали типом вопроса; к вопросам с
несколькими ответами добавлена подсказка, как в 0030.

Эти тесты становятся допусками своих РМ (`lab_key`). Прежние допуски «РМ № N. …: проверка знаний»
(0030, 0033) уходят в архив без `lab_key`: попытки и оценки по ним остаются, но допуск от них больше
не зависит. Трогаются только тесты с этими названиями: свои тесты преподавателя остаются как были.
Тест ищется по заголовку и повторно не создаётся. Идущее практическое занятие тоже переходит на
новый тест РМ, если прежний на этом занятии ещё не запускали; завершённые занятия не меняются.

Откат возвращает допуском «проверку знаний» (опубликованной) и удаляет новые тесты вместе с
вопросами, но только те, что ещё ни разу не запускали: результаты обучающихся терять нельзя.
Запущенный новый тест после отката остаётся в архиве без `lab_key`.

Revision ID: 0038
Revises: 0037
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MULTIPLE_HINT = " Отметьте все верные варианты."

RM1_TEST: dict[str, Any] = {
    "title": "РМ № 1. Точка-точка: входное тестирование",
    "description": (
        "Входное тестирование перед РМ № 1: профиль модема, тип канала, Site setup, управление "
        "трактом передачи и доступ к управлению модемом UHP в топологии «точка-точка»."
    ),
    "questions": [
        {
            "type": "single",
            "text": "Какой профиль активируется при настройке модема в топологии «точка-точка»?",
            "options": [
                ("Star station", False),
                ("SCPC modem", True),
                ("Point to point", False),
                ("Профиль активировать не обязательно", False),
            ],
        },
        {
            "type": "single",
            "text": "Какой тип канала организуется в топологии «точка-точка»?",
            "options": [
                ("TDM/SCPC", True),
                ("E1", False),
                ("TDMA", False),
                ("DAMA inroute", False),
            ],
        },
        {
            "type": "single",
            "text": "На что влияет величина SCPC mode во вкладке Site setup?",
            "options": [
                ("На точность юстировки антенны", False),
                ("На режим модуляции в канале", False),
                ("На полосу захвата демодулятора", True),
            ],
        },
        {
            "type": "single",
            "text": (
                "Каким образом осуществляется управление трактом передачи при работе станции "
                "с модемом UHP в топологии «точка-точка»?"
            ),
            "options": [
                ("Автоматически по команде от центральной станции", False),
                ("Оператором станции", True),
                ("Тракт передачи в топологии «точка-точка» не задействуется", False),
            ],
        },
        {
            "type": "multiple",
            "text": "По какому IP-адресу осуществляется доступ к управлению модемом UHP?"
            + MULTIPLE_HINT,
            "options": [
                ("192.168.1.1/24", False),
                ("192.168.222.222/29", True),
                ("192.168.222.222/24", False),
                ("10.0.0.1XX/24, где XX — последние цифры серийного номера модема", True),
            ],
        },
    ],
}

RM2_TEST: dict[str, Any] = {
    "title": "РМ № 2. Точка-многоточка: входное тестирование",
    "description": (
        "Входное тестирование перед РМ № 2: профиль центральной станции, тип прямого канала, "
        "информационная скорость, управление трактом передачи АС и ёмкость прямого канала."
    ),
    "questions": [
        {
            "type": "single",
            "text": (
                "Какой профиль активируется при настройке модема в топологии «точка-многоточка» "
                "на центральной станции?"
            ),
            "options": [
                ("DAMA hub", True),
                ("Profile central", False),
                ("Hubless", False),
                (
                    "Профиль активировать необходимо только при настройке модема "
                    "в топологии «звезда»",
                    False,
                ),
            ],
        },
        {
            "type": "single",
            "text": (
                "Какой тип канала организуется в топологии «точка-многоточка» "
                "в направлении ЦЗС — АС?"
            ),
            "options": [
                ("DAMA inroute", False),
                ("E1", False),
                ("TDMA", False),
                ("TDM/SCPC", True),
            ],
        },
        {
            "type": "multiple",
            "text": (
                "От чего зависит информационная скорость в канале спутниковой связи, "
                "организованного модемами UHP?"
            )
            + MULTIPLE_HINT,
            "options": [
                ("От символьной (технической) скорости", True),
                ("От скорости помехоустойчивого кодирования", True),
                ("От скорости и направления ветра в месте установки станции", False),
                (
                    "От протокола взаимодействия модемов через спутниковый канал "
                    "(в том числе наличия пилот-сигналов)",
                    True,
                ),
                ("От варианта исполнения модема UHP", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Каким образом осуществляется управление трактом передачи абонентской станции "
                "с модемом UHP в топологии «точка-многоточка»?"
            ),
            "options": [
                ("Автоматически по команде от центральной станции", True),
                ("Оператором станции", False),
                ("Тракт передачи в топологии «точка-многоточка» не задействуется", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Сколько абонентских станций (максимально) обслуживаются контроллером прямого "
                "канала модема UHP при работе в топологии «точка-многоточка»?"
            ),
            "options": [
                ("Одна", False),
                ("Две", False),
                ("8448", False),
                ("2040", True),
            ],
        },
    ],
}

RM3_TEST: dict[str, Any] = {
    "title": "РМ № 3. Звезда: входное тестирование",
    "description": (
        "Входное тестирование перед РМ № 3: профили центральной и абонентских станций, тип "
        "обратного канала, настройки Timing, управление трактом передачи, таблица маршрутизации."
    ),
    "questions": [
        {
            "type": "single",
            "text": (
                "Какой профиль активируется при настройке модема в топологии «звезда» "
                "на центральной станции?"
            ),
            "options": [
                ("На центральной — DAMA hub, на абонентских — DAMA station", False),
                ("На центральной — Profile central, на абонентских — Profile client", False),
                ("На центральной — Star hub (MF hub), на абонентских — Star station", True),
                ("SCPC modem на всех модемах", False),
            ],
        },
        {
            "type": "single",
            "text": "Какой тип канала организуется в топологии «звезда» в направлении АС — ЦЗС?",
            "options": [
                ("Многолучевый канал с замираниями", False),
                ("TDMA (MF-TDMA)", True),
                ("TDM/SCPC", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Для чего необходимы настройки Timing на станциях при работе в топологии «звезда»?"
            ),
            "options": [
                ("Для установления точного времени с учётом часовых поясов", False),
                (
                    "Для синхронизации передачи абонентских станций, расположенных в зоне "
                    "обслуживания космических аппаратов",
                    True,
                ),
                ("Для синхронизации точного времени по сигналам GPS (ГЛОНАСС)", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Каким образом осуществляется управление трактом передачи при работе центральной "
                "станции с модемом UHP в топологии «звезда»?"
            ),
            "options": [
                ("Удалённо оператором мобильной связи", False),
                ("Оператором станции", True),
                ("Автоматически по команде от центральной станции", False),
            ],
        },
        {
            "type": "single",
            "text": "Что означает индекс «M» в таблице маршрутизации для указанной подсети?",
            "options": [
                ("Исходящий маршрут", True),
                ("Метка входящего трафика", False),
                ("Данная сеть работает в режиме модуляции", False),
                ("Порядковый индекс подсети (по алфавиту)", False),
            ],
        },
    ],
}

ENTRY_TESTS: tuple[dict[str, Any], ...] = (RM1_TEST, RM2_TEST, RM3_TEST)
TITLES: tuple[str, ...] = tuple(test["title"] for test in ENTRY_TESTS)

# lab_key РМ → (новый допуск «входное тестирование», прежний допуск «проверка знаний»).
RM_TESTS: dict[str, tuple[str, str]] = {
    "r448tn-c-band": (RM1_TEST["title"], "РМ № 1. Точка-точка: проверка знаний"),
    "rm2": (RM2_TEST["title"], "РМ № 2. Точка-многоточка: проверка знаний"),
    "rm3": (RM3_TEST["title"], "РМ № 3. Звезда: проверка знаний"),
}

tests = sa.table(
    "tests",
    sa.column("id", sa.Integer),
    sa.column("title", sa.String),
    sa.column("description", sa.Text),
    sa.column("time_limit_sec", sa.Integer),
    sa.column("shuffle_questions", sa.Boolean),
    sa.column("shuffle_options", sa.Boolean),
    sa.column("questions_per_attempt", sa.Integer),
    sa.column("show_result_to_student", sa.Boolean),
    sa.column("pass_thresholds", JSONB),
    sa.column("status", sa.String),
    sa.column("discipline", sa.String),
    sa.column("lab_key", sa.String),
)
questions = sa.table(
    "questions",
    sa.column("id", sa.Integer),
    sa.column("test_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("type", sa.String),
    sa.column("text", sa.Text),
    sa.column("points", sa.Integer),
    sa.column("tolerance_mode", sa.String),
)
question_options = sa.table(
    "question_options",
    sa.column("question_id", sa.Integer),
    sa.column("position", sa.Integer),
    sa.column("text", sa.Text),
    sa.column("is_correct", sa.Boolean),
)
test_sessions = sa.table(
    "test_sessions",
    sa.column("id", sa.Integer),
    sa.column("test_id", sa.Integer),
    sa.column("lesson_id", sa.Integer),
)
practice_lessons = sa.table(
    "practice_lessons",
    sa.column("id", sa.Integer),
    sa.column("status", sa.String),
    sa.column("test_ids", JSONB),
)


def _seed_test(conn: sa.Connection, test: dict[str, Any]) -> None:
    if conn.scalar(sa.select(tests.c.id).where(tests.c.title == test["title"])) is not None:
        return
    test_id = conn.scalar(
        tests.insert()
        .values(
            title=test["title"],
            description=test["description"],
            time_limit_sec=300,
            shuffle_questions=True,
            shuffle_options=True,
            questions_per_attempt=None,
            show_result_to_student=True,
            pass_thresholds={"5": 90, "4": 75, "3": 60},
            status="published",
            discipline="skrrss",
            lab_key=None,
        )
        .returning(tests.c.id)
    )
    for position, question in enumerate(test["questions"]):
        question_id = conn.scalar(
            questions.insert()
            .values(
                test_id=test_id,
                position=position,
                type=question["type"],
                text=question["text"],
                points=1,
                tolerance_mode="abs",
            )
            .returning(questions.c.id)
        )
        for option_position, (text, is_correct) in enumerate(question["options"]):
            conn.execute(
                question_options.insert().values(
                    question_id=question_id,
                    position=option_position,
                    text=text,
                    is_correct=is_correct,
                )
            )


def _seed(conn: sa.Connection) -> None:
    for test in ENTRY_TESTS:
        _seed_test(conn, test)


def _switch_active_lessons(conn: sa.Connection, from_title: str, to_title: str) -> None:
    """Идущее занятие переходит на другой тест РМ, если прежний на нём ещё не запускали."""
    from_id = conn.scalar(sa.select(tests.c.id).where(tests.c.title == from_title))
    to_id = conn.scalar(sa.select(tests.c.id).where(tests.c.title == to_title))
    if from_id is None or to_id is None:
        return
    rows = conn.execute(
        sa.select(practice_lessons.c.id, practice_lessons.c.test_ids).where(
            practice_lessons.c.status == "active"
        )
    )
    for lesson_id, test_ids in rows.all():
        test_ids = dict(test_ids or {})
        keys = [key for key, test_id in test_ids.items() if test_id == from_id]
        launched = conn.scalar(
            sa.select(sa.func.count())
            .select_from(test_sessions)
            .where(test_sessions.c.lesson_id == lesson_id, test_sessions.c.test_id == from_id)
        )
        if not keys or launched:
            continue
        test_ids.update(dict.fromkeys(keys, to_id))
        conn.execute(
            practice_lessons.update()
            .where(practice_lessons.c.id == lesson_id)
            .values(test_ids=test_ids)
        )


def _make_admissions(conn: sa.Connection) -> None:
    for lab_key, (new_title, old_title) in RM_TESTS.items():
        _switch_active_lessons(conn, old_title, new_title)
        conn.execute(
            tests.update()
            .where(tests.c.lab_key == lab_key, tests.c.title == old_title)
            .values(lab_key=None, status="archived")
        )
        conn.execute(
            tests.update()
            .where(tests.c.title == new_title, tests.c.lab_key.is_(None))
            .values(lab_key=lab_key, status="published")
        )


def _restore_admissions(conn: sa.Connection) -> None:
    for lab_key, (new_title, old_title) in RM_TESTS.items():
        _switch_active_lessons(conn, new_title, old_title)
        conn.execute(
            tests.update()
            .where(tests.c.lab_key == lab_key, tests.c.title == new_title)
            .values(lab_key=None, status="archived")
        )
        conn.execute(
            tests.update()
            .where(tests.c.title == old_title, tests.c.lab_key.is_(None))
            .values(lab_key=lab_key, status="published")
        )


def _remove(conn: sa.Connection) -> None:
    # Запущенный хотя бы раз тест не трогаем: каскад унёс бы попытки и ответы обучающихся.
    launched = sa.exists().where(test_sessions.c.test_id == tests.c.id)
    conn.execute(
        tests.delete().where(tests.c.title.in_(TITLES), tests.c.lab_key.is_(None), ~launched)
    )


def upgrade() -> None:
    conn = op.get_bind()
    _seed(conn)
    _make_admissions(conn)


def downgrade() -> None:
    conn = op.get_bind()
    _restore_admissions(conn)
    _remove(conn)
