"""knowledge tests for practical lessons RM 1, RM 2 and RM 3

Три опубликованных теста в разделе «Тестирование», по 5 вопросов на каждое рабочее место: РМ № 1
«точка-точка», РМ № 2 «точка-многоточка» и РМ № 3 «звезда». Вопросы — по сути работы обучающегося на
модемах: роли модемов, вкладки профиля, Site setup, C/N и его нормы, IP routing, порядок действий.
Значений частотного плана (частот, адресов, SVLAN) в вопросах нет: планов несколько и они меняются.
Ответы сверены с заданием (services/lab_tasks.py) и проверками (services/*_progress.py).

Это не тесты-допуски: `lab_key` у них нет, допуск к занятию от них не зависит. Владельца у теста
нет (в таблице tests нет teacher_id): тесты общие, дисциплина СКРРСС, как у тестов-допусков.

Тест ищется по заголовку и повторно не создаётся. Откат удаляет только эти тесты вместе с вопросами
и вариантами (ON DELETE CASCADE), и только если их ещё ни разу не запускали: результаты обучающихся
при откате схемы терять нельзя.

Revision ID: 0030
Revises: 0029
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MULTIPLE_HINT = " Отметьте все верные варианты."

RM1_TEST: dict[str, Any] = {
    "title": "РМ № 1. Точка-точка: проверка знаний",
    "description": (
        "Связь «точка-точка» на станциях Р-448ТН (С-диапазон, без КА): режим профиля, тракты "
        "Site setup, уровень передачи по C/N, IP routing."
    ),
    "questions": [
        {
            "type": "single",
            "text": "Какой режим профиля выбирают на вкладке Basic на модемах станций РМ № 1?",
            "options": [
                ("Станция № 1 — DAMA hub, станция № 2 — DAMA station", False),
                ("Обе станции — SCPC modem", True),
                ("Станция № 1 — MF hub, станция № 2 — Star station", False),
                ("Обе станции — DAMA inroute", False),
            ],
        },
        {
            "type": "multiple",
            "text": (
                "Какие отметки в Site setup станции РМ № 1 соответствуют заданию? Строка приёма "
                "в зависимости от прошивки называется Rx1 или Receive."
            )
            + MULTIPLE_HINT,
            "options": [
                ("Строка приёма: Power отмечен — питание подаётся на LNB", True),
                ("Transmit: Power отмечен — питание подаётся на BUC", False),
                ("Transmit: 10MHz отмечен — опорная подаётся на BUC", True),
                ("Строка приёма: 10MHz отмечен — опорная подаётся на LNB", False),
                ("Transmit: SpInv отмечен — спектр передачи инвертирован", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Почему на РМ № 1 SpInv отмечают в строке приёма (Rx1 или Receive), "
                "а в строке Transmit — нет?"
            ),
            "options": [
                ("LO передачи выше несущей: ПЧ = LO − RF, спектр инвертирован", False),
                ("LO приёма ниже несущей: ПЧ = RF − LO, спектр инвертирован", False),
                ("LO приёма выше несущей: ПЧ = LO − RF, спектр инвертирован", True),
                ("SpInv включает питание LNB, а BUC питание не нужно", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "C/N сигнала станции № 1 на демодуляторе станции № 2 выше нормы 6–10 дБ. "
                "Что нужно сделать?"
            ),
            "options": [
                ("Станция № 2: Modulator, увеличить число в TX level (-dBm)", False),
                ("Станция № 1: Modulator, уменьшить число в TX level (-dBm)", False),
                ("Станция № 1: вкладка TLC, поставить галку TLC enable", False),
                ("Станция № 1: Modulator, увеличить число в TX level (-dBm)", True),
            ],
        },
        {
            "type": "single",
            "text": (
                "Как в IP routing станции РМ № 1 заводятся TX map и SVLAN RX, чтобы данные "
                "доходили до корреспондента и обратно?"
            ),
            "options": [
                ("TX map: сеть корреспондента в свой SVLAN; SVLAN RX: SVLAN корреспондента", True),
                ("TX map: своя сеть в SVLAN корреспондента; SVLAN RX: свой SVLAN", False),
                ("TX map: сеть корреспондента в SVLAN корреспондента; SVLAN RX: свой SVLAN", False),
                ("TX map: своя сеть в свой SVLAN; SVLAN RX: SVLAN корреспондента", False),
            ],
        },
    ],
}

RM2_TEST: dict[str, Any] = {
    "title": "РМ № 2. Точка-многоточка: проверка знаний",
    "description": (
        "Связь «точка-многоточка»: роли центра, inroute и станций, Return channel, порядок "
        "входа станции в связь, C/N прямого канала, полоса поиска несущей."
    ),
    "questions": [
        {
            "type": "multiple",
            "text": "Что верно для модема inroute (режим DAMA inroute)?" + MULTIPLE_HINT,
            "options": [
                ("Принимает обратный канал станции № 2", True),
                ("Передаёт станции № 2 свой прямой канал", False),
                ("Задаёт передачу станции № 2 в своём Return channel 1", True),
                ("Вкладок TDM/SCPC TX и Modulator у него нет", True),
                ("Стоит в отдельной сети, не в сети центра", False),
            ],
        },
        {
            "type": "single",
            "text": "Как центр или inroute узнаёт в Return channel 1 «свою» станцию?",
            "options": [
                ("По IP-адресу станции из её IP routing", False),
                ("По номеру SVLAN, в который станция передаёт", False),
                ("По частоте приёма, вписанной на станции", False),
                ("По последним 5 цифрам серийного номера станции", True),
            ],
        },
        {
            "type": "single",
            "text": (
                "Станция РМ № 2 запущена: лампа DEM1 горит, а MOD не горит. "
                "Что проверить в первую очередь?"
            ),
            "options": [
                ("Запись станции в Return channel 1 её приёмника", True),
                ("Частоту и SymRate на вкладке TDM/SCPC RX станции", False),
                ("Записи TX map и SVLAN RX в IP routing станции", False),
                ("Выполнен ли на станции SaveConfig", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "C/N прямого канала на обеих станциях выше нормы 6–12 дБ. Где уменьшают уровень "
                "передачи прямого канала?"
            ),
            "options": [
                ("В Return channel 1 центра", False),
                ("В Return channel 1 inroute", False),
                ("На вкладке Modulator центра", True),
                ("На вкладке Modulator станций", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Зачем зазор между несущими соседних групп на общей шине ПЧ делают больше "
                "полосы поиска несущей (Carrier search bw)?"
            ),
            "options": [
                ("Чтобы TLC не повышал уровень передачи соседней группы", False),
                ("Чтобы демодулятор не захватил несущую чужой группы", True),
                ("Чтобы модем принял частоту профиля без ошибки", False),
                ("Чтобы SVLAN соседних групп не пересекались", False),
            ],
        },
    ],
}

RM3_TEST: dict[str, Any] = {
    "title": "РМ № 3. Звезда: проверка знаний",
    "description": (
        "Сеть «звезда» на модемах CEL-20X: что настраивает центр (MF hub) и станции (Star "
        "station), две нормы C/N и регулировка через TLC, вход станции в сеть."
    ),
    "questions": [
        {
            "type": "multiple",
            "text": (
                "Какие вкладки профиля на РМ № 3 есть и настраиваются только на центре (MF hub)?"
                + MULTIPLE_HINT
            ),
            "options": [
                ("TDMA RF", True),
                ("TLC", False),
                ("TDM/SCPC TX", True),
                ("Modulator", False),
                ("TDMA prot", True),
            ],
        },
        {
            "type": "single",
            "text": (
                "Где смотреть C/N обратного канала станции, принятого центром, и какая у него "
                "норма?"
            ),
            "options": [
                ("На центре: Network → Stations, столбец BdRX; 10–16 дБ", False),
                ("На центре: Overview, строка Demodulator-1; 6–10 дБ", False),
                ("На станции: Overview, строка Demodulator-1; 10–16 дБ", False),
                ("На центре: Network → Stations, столбец BdRX; 6–10 дБ", True),
            ],
        },
        {
            "type": "single",
            "text": (
                "C/N прямого канала на станциях выше нормы. Уровень держит TLC. "
                "Как привести C/N к норме?"
            ),
            "options": [
                ("TLC центра: уменьшить Desired C/N on stations side", True),
                ("TLC центра: уменьшить Desired C/N on local hub/SCPC side", False),
                ("TLC станций: уменьшить Desired C/N on stations side", False),
                ("TLC центра: увеличить Desired C/N on stations side", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Почему станциям РМ № 3, в отличие от РМ № 2, не нужны Serial number "
                "и Return channel?"
            ),
            "options": [
                ("Станции РМ № 3 только принимают и ничего не передают", False),
                ("На центре отмечено «Do not check for stations»", True),
                ("Серийный номер станции вписывается в Site setup центра", False),
                ("Центр узнаёт станции по IP-адресам из IP routing", False),
            ],
        },
        {
            "type": "single",
            "text": (
                "Станция РМ № 3 настроена, профиль запущен, но State — No RX и DEM1 не горит. "
                "Что проверить в первую очередь?"
            ),
            "options": [
                ("Вкладку TDMA RF на модеме самой станции", False),
                ("Записи SVLAN RX в IP routing станции", False),
                ("Запущен ли центр и верен ли приём станции", True),
                ("Выполнен ли на станции SaveConfig", False),
            ],
        },
    ],
}

KNOWLEDGE_TESTS: tuple[dict[str, Any], ...] = (RM1_TEST, RM2_TEST, RM3_TEST)
TITLES: tuple[str, ...] = tuple(test["title"] for test in KNOWLEDGE_TESTS)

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
    "test_sessions", sa.column("id", sa.Integer), sa.column("test_id", sa.Integer)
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
    for test in KNOWLEDGE_TESTS:
        _seed_test(conn, test)


def _remove(conn: sa.Connection) -> None:
    # Запущенный хотя бы раз тест не трогаем: каскад унёс бы попытки и ответы обучающихся.
    launched = sa.exists().where(test_sessions.c.test_id == tests.c.id)
    conn.execute(
        tests.delete().where(tests.c.title.in_(TITLES), tests.c.lab_key.is_(None), ~launched)
    )


def upgrade() -> None:
    _seed(op.get_bind())


def downgrade() -> None:
    _remove(op.get_bind())
