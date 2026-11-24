"""admission test for practical lesson RM 3

Тест-допуск «РМ № 3: входной контроль»: 15 типовых вопросов (пока пример) по сети «звезда» на
модемах CEL-20X. Оформлен как допуск к РМ № 3 и сразу опубликован: допуск проверяет любой тест с
`lab_key` занятия независимо от статуса, поэтому с черновиком, который обучающиеся не могут пройти,
занятие не запустить без явного разрешения преподавателя.

Откат удаляет тест вместе с вопросами и вариантами (ON DELETE CASCADE), но только если его ещё ни
разу не запускали: результаты обучающихся при откате схемы терять нельзя.

Revision ID: 0026
Revises: 0025
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RM3_KEY = "rm3"
RM3_TITLE = "РМ № 3: входной контроль"
RM3_QUESTIONS = [
    {
        "text": "Какие режимы профиля выбирают на модемах этого рабочего места?",
        "options": [
            ("Центр — Star station, станции — MF hub", False),
            ("Центр — DAMA hub, станции — DAMA station", False),
            ("Центр — MF hub, станции — Star station", True),
            ("Центр и станции — SCPC modem", False),
        ],
    },
    {
        "text": "Как данные идут от станции № 1 к станции № 2?",
        "options": [
            ("Напрямую по каналу между станциями, минуя центр", False),
            ("По обратному каналу на центр, затем по прямому каналу", True),
            ("По обратному каналу TDMA, который слушает станция № 2", False),
            ("По прямому каналу, который передаёт сама станция № 1", False),
        ],
    },
    {
        "text": "Почему прямой канал организован как TDM, а обратные каналы — как TDMA?",
        "options": [
            ("TDM помехоустойчивее TDMA, а прямой канал важнее обратных", False),
            ("TDMA занимает меньше полосы, поэтому им экономят спектр", False),
            ("Модемы станций не умеют передавать непрерывную несущую", False),
            ("Центр передаёт один, а станции делят каналы по времени", True),
        ],
    },
    {
        "text": (
            "Частота приёма прямого канала 11 350 000 кГц, Rx1 LO 10 000 000 кГц. "
            "Какова промежуточная частота?"
        ),
        "options": [
            ("1 350 000 кГц", True),
            ("21 350 000 кГц", False),
            ("1 355 394 кГц", False),
            ("2 800 000 кГц", False),
        ],
    },
    {
        "text": "Почему станция не выходит на передачу, пока не принят прямой канал?",
        "options": [
            ("Прямой канал подаёт питание на передатчик станции", False),
            ("Без приёма станция не знает своего IP-адреса", False),
            ("Из прямого канала она получает синхронизацию и разрешение", True),
            ("Передача запрещена, пока на центре не нажата кнопка Apply", False),
        ],
    },
    {
        "text": "На станции горит лампа DEM1, но не горит MOD. Что это значит?",
        "options": [
            ("Прямой канал принят, но передача ещё не началась", True),
            ("Станция передаёт, но прямой канал ещё не принят", False),
            ("Профиль не запущен: нет ни приёма, ни передачи", False),
            ("Связь полностью установлена, трафик идёт", False),
        ],
    },
    {
        "text": (
            "TLC центра держит Desired C/N 7,5 дБ на своей стороне. C/N сигнала станции на "
            "центре упало до 6 дБ. Что сделает TLC?"
        ),
        "options": [
            ("Понизит уровень передачи станции", False),
            ("Сменит MODCOD обратного канала", False),
            ("Понизит уровень передачи центра", False),
            ("Повысит уровень передачи станции", True),
        ],
    },
    {
        "text": (
            "Условия приёма ухудшились, запаса уровня передачи у станции не осталось. "
            "Что сделает TDMA ACM?"
        ),
        "options": [
            ("Повысит SymRate обратного канала", False),
            ("Выберет более устойчивый MODCOD", True),
            ("Понизит уровень передачи станции", False),
            ("Сменит частоту прямого канала", False),
        ],
    },
    {
        "text": (
            "Станция № 2 шлёт пакет в сеть центра 192.168.1.0/24. Какая запись задаёт его SVLAN?"
        ),
        "options": [
            ("SVLAN RX 1", False),
            ("IP address 192.168.3.1/24", False),
            ("TX map 192.168.1.0/24 в SVLAN 3", True),
            ("TX map 192.168.1.0/24 в SVLAN 1", False),
        ],
    },
    {
        "text": (
            "На центре убрали запись SVLAN RX 3. От какой станции он перестанет принимать трафик?"
        ),
        "options": [
            ("От станции № 1", False),
            ("От станции № 2", True),
            ("От станции № 3", False),
            ("От всех трёх станций", False),
        ],
    },
    {
        "text": "Почему в профиле Star station нет вкладок TDM/SCPC TX и TDMA RF?",
        "options": [
            ("Вкладки появятся только после запуска профиля", False),
            ("Станция только принимает и ничего не передаёт", False),
            ("Эти параметры станция берёт из Site setup", False),
            ("Прямой канал и параметры TDMA задаёт центр", True),
        ],
    },
    {
        "text": "Что настраивают на вкладке TDMA prot, а не на вкладке TDMA RF?",
        "options": [
            ("Frame length, Slot size и число станций", True),
            ("SymRate и MODCOD обратных каналов TDMA", False),
            ("Частоты RX и TX обоих каналов TDMA", False),
            ("Режим профиля и его автозапуск", False),
        ],
    },
    {
        "text": "Что означает настройка «Do not check for stations» на вкладке TDMA prot?",
        "options": [
            ("Центр перестаёт выделять станциям слоты", False),
            ("Станции не проверяют принятый прямой канал", False),
            ("Центр не проверяет список станций", True),
            ("Центр не контролирует C/N станций", False),
        ],
    },
    {
        "text": (
            "Настройки применены кнопкой Apply, но SaveConfig не выполнен. "
            "Что будет после перезагрузки?"
        ),
        "options": [
            ("Значения сохранятся: Apply записал их в память", False),
            ("Настройки потеряются: они не были сохранены", True),
            ("Модем не загрузится, пока не выполнен SaveConfig", False),
            ("Сохранятся только настройки вкладки Basic", False),
        ],
    },
    {
        "text": (
            "Профиль настроен, но модем его не запускает. Какие отметки нужны на вкладке Basic?"
        ),
        "options": [
            ("TX on и Autorun", False),
            ("Valid и TX on", False),
            ("Autorun и Enable", False),
            ("Valid и Autorun", True),
        ],
    },
]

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


def _seed_rm3(conn: sa.Connection) -> None:
    if conn.scalar(sa.select(tests.c.id).where(tests.c.lab_key == RM3_KEY)) is not None:
        return
    test_id = conn.scalar(
        tests.insert()
        .values(
            title=RM3_TITLE,
            description=(
                "Тест-допуск к РМ № 3: сеть «звезда» на модемах CEL-20X (MF hub и Star station)."
            ),
            time_limit_sec=300,
            shuffle_questions=True,
            shuffle_options=True,
            questions_per_attempt=None,
            show_result_to_student=True,
            pass_thresholds={"5": 90, "4": 75, "3": 60},
            status="published",
            discipline="skrrss",
            lab_key=RM3_KEY,
        )
        .returning(tests.c.id)
    )
    for position, question in enumerate(RM3_QUESTIONS):
        question_id = conn.scalar(
            questions.insert()
            .values(
                test_id=test_id,
                position=position,
                type="single",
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


def _remove_rm3(conn: sa.Connection) -> None:
    # Запущенный хотя бы раз тест не трогаем: каскад унёс бы попытки и ответы обучающихся.
    launched = sa.exists().where(test_sessions.c.test_id == tests.c.id)
    conn.execute(
        tests.delete().where(tests.c.lab_key == RM3_KEY, tests.c.title == RM3_TITLE, ~launched)
    )


def upgrade() -> None:
    _seed_rm3(op.get_bind())


def downgrade() -> None:
    _remove_rm3(op.get_bind())
