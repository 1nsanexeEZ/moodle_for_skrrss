from PySide6.QtWidgets import QPushButton

from app.labs.agent import ROLE_TITLES as AGENT_TITLES
from app.labs.agent import LabAgent, describe_modem_task
from app.ui.lab_task_card import ROLE_TITLES as CARD_TITLES
from app.ui.lab_task_card import LabTaskCard

MODEM_TASK = {
    "launch_id": 9,
    "lab_title": "Связь SCPC «точка-точка» между модемами UHP-20X",
    "action": "configure_modem",
    "next_poll_after_seconds": 10,
    "modems": [
        {
            "title": "Место 1 — A",
            "web_url": "http://10.0.0.191",
            "student_name": "Иванов Иван",
            "is_yours": True,
        },
        {
            "title": "Место 1 — B",
            "web_url": "http://10.0.0.192",
            "student_name": "Петров Пётр",
            "is_yours": False,
        },
    ],
}


class StubApi:
    def __init__(self):
        self.report = None

    def get_lab_command(self, callback):
        callback(
            {
                "launch_id": 9,
                "action": "collect_observation",
                "next_poll_after_seconds": 3,
            },
            None,
        )

    def report_lab_observation(self, launch_id, event_type, payload, callback):
        self.report = (launch_id, event_type, payload)
        callback({"status": "accepted"}, None)


class StubRouter:
    def fetch_status(self, callback):
        callback({"device": "Heimdall-lab-simulator", "sample_sequence": 3}, None)


class StubOfflineRouter:
    def fetch_status(self, callback):
        callback(None, "offline")


class StubUhpRouter:
    def fetch_status(self, callback):
        callback(
            {
                "protocol": "uhp20x",
                "device_model": "UHP-20X",
                "unit_state": "Operation",
            },
            None,
        )


def test_agent_collects_and_reports_simulated_router_observation(qapp):
    api = StubApi()
    agent = LabAgent(api, router=StubRouter())
    statuses = []
    agent.status_changed.connect(statuses.append)

    agent.start()

    assert api.report == (
        9,
        "router_observation",
        {"device": "Heimdall-lab-simulator", "sample_sequence": 3},
    )
    assert statuses[-1] == "Данные отправлены преподавателю."
    agent.stop()


def test_agent_reports_router_unreachable_without_blocking_or_losing_assignment(qapp):
    api = StubApi()
    agent = LabAgent(api, router=StubOfflineRouter())
    statuses = []
    agent.status_changed.connect(statuses.append)

    agent.start()

    assert api.report == (9, "router_unreachable", {"error": "offline"})
    assert statuses[-1] == "Отчёт об ошибке устройства передан преподавателю."
    agent.stop()


def test_agent_reports_uhp20x_status_as_typed_device_observation(qapp):
    api = StubApi()
    agent = LabAgent(api, router=StubUhpRouter())

    agent.start()

    assert api.report[1] == "uhp_status"
    assert api.report[2]["protocol"] == "uhp20x"
    agent.stop()


class StubModemTaskApi:
    def get_lab_command(self, callback):
        callback(MODEM_TASK, None)

    def report_lab_observation(self, launch_id, event_type, payload, callback):
        raise AssertionError("модемы опрашивает сервер: клиент ничего не отправляет")


class UnusedRouter:
    def fetch_status(self, callback):
        raise AssertionError("в лабораторной с модемами клиент не читает устройство")


def test_agent_shows_assigned_modem_when_server_polls_modems(qapp):
    agent = LabAgent(StubModemTaskApi(), router=UnusedRouter())
    statuses = []
    agent.status_changed.connect(statuses.append)

    agent.start()

    assert "Ваш модем «Место 1 — A» — http://10.0.0.191." in statuses[-1]
    assert "Напарник: Петров Пётр, модем «Место 1 — B»." in statuses[-1]
    assert "192.168.222.222" in statuses[-1]
    assert agent._poll_interval_ms == 10_000
    agent.stop()


def test_agent_hands_modem_task_to_dashboard_and_clears_it(qapp):
    agent = LabAgent(StubModemTaskApi(), router=UnusedRouter())
    tasks = []
    agent.task_changed.connect(tasks.append)

    agent.start()
    assert tasks[-1] is MODEM_TASK

    agent._handle_command(agent._generation, None, None)  # лабораторная закончилась
    assert tasks[-1] is None
    agent.stop()


def test_dashboard_card_shows_task_sections_and_progress(qapp):
    from app.ui.dashboard_screen import DashboardScreen

    screen = DashboardScreen()
    command = MODEM_TASK | {
        "progress_percent": 40,
        "my_progress_percent": 55,
        "stage_title": "Обратный канал: станция → центр",
        "pair_status": "monitoring",
        "task": {
            "goal": "Пара 1: поднять связь DAMA",
            "sections": [
                {
                    "title": "Модем «Место 1 — A» — станция, DAMA station",
                    "params": [{"name": "RX — прямой канал центра", "value": "1 410 000 кГц"}],
                    "steps": [
                        "Site setup\nСлева нажмите «Site setup».\nНажмите Apply.",
                        "Save config",
                    ],
                }
            ],
        },
    }

    screen.set_lab_task(command)

    card = screen.lab_card
    assert not card.isHidden()
    assert card.percent.text() == "Вы: 55 %"
    assert card.pair_percent.text() == "пара: 40 %"
    assert card.progress.value() == 55
    assert card.stage.text() == "Следующий этап: Обратный канал: станция → центр"
    texts = [widget.text() for widget in card.findChildren(type(card.title)) if widget.text()]
    assert any("http://10.0.0.191" in text for text in texts)
    assert "Модем «Место 1 — A» — станция, DAMA station" in texts
    assert "1 410 000 кГц" in texts
    # Шаги — отдельные карточки: номер, заголовок и действия по строке.
    assert "ШАГИ · 2" in texts
    assert {"Site setup", "Слева нажмите «Site setup».", "Нажмите Apply.", "Save config"} <= set(
        texts
    )

    screen.set_lab_task(None)
    assert card.isHidden()


def test_modem_task_lists_both_modems_when_student_works_alone():
    task = MODEM_TASK | {
        "modems": [
            MODEM_TASK["modems"][0],
            MODEM_TASK["modems"][1] | {"student_name": None, "is_yours": True},
        ]
    }

    text = describe_modem_task(task)

    assert (
        "Ваши модемы: «Место 1 — A» — http://10.0.0.191, «Место 1 — B» — http://10.0.0.192." in text
    )
    assert "Напарник" not in text


def test_modem_task_shows_two_modems_of_one_student_on_rm2():
    task = MODEM_TASK | {
        "lab_title": "РМ № 2. Точка-многоточка",
        "modems": [
            {"title": "Стол 1", "web_url": "http://h", "is_yours": True, "role": "rm2_hub"},
            {"title": "Стол 2", "web_url": "http://i", "is_yours": True, "role": "rm2_inroute"},
            {"title": "Стол 3", "student_name": "Сидоров", "role": "rm2_station1"},
            {"title": "Стол 4", "student_name": "Сидоров", "role": "rm2_station2"},
        ],
    }

    text = describe_modem_task(task)

    assert "Ваши модемы:" in text
    assert "«Стол 1» (DAMA Hub) — http://h" in text
    assert "«Стол 2» (DAMA Inroute) — http://i" in text
    assert "Напарник: Сидоров, модем «Стол 3» (DAMA Station № 1)" in text


def test_modem_task_names_dama_roles():
    task = MODEM_TASK | {
        "lab_title": "Связь DAMA: центр и станция",
        "modems": [
            MODEM_TASK["modems"][0] | {"role": "station"},
            MODEM_TASK["modems"][1] | {"role": "hub"},
        ],
    }

    text = describe_modem_task(task)

    assert "Ваш модем «Место 1 — A» (станция, DAMA station) — http://10.0.0.191." in text
    assert "Напарник: Петров Пётр, модем «Место 1 — B» (центр, DAMA hub)." in text


STAR_COMMAND = {
    "launch_id": 11,
    "lab_title": "РМ № 3. Звезда",
    "action": "configure_modem",
    "next_poll_after_seconds": 10,
    "progress_percent": 10,
    "my_progress_percent": 10,
    "modems": [
        {
            "title": "Центр",
            "web_url": "http://10.215.17.31",
            "student_name": "Петров Пётр",
            "is_yours": False,
            "role": "rm3_hub",
        },
        {
            "title": "Стол 2",
            "web_url": "http://10.215.17.32",
            "student_name": "Иванов Иван",
            "is_yours": True,
            "role": "rm3_station1",
        },
        {
            "title": "Стол 3",
            "web_url": "http://10.215.17.33",
            "student_name": "Иванов Иван",
            "is_yours": True,
            "role": "rm3_station2",
        },
    ],
    "task": {
        "goal": "Группа 1: звезда",
        "sections": [{"title": "Модем «Стол 3»", "params": [], "steps": []}],
    },
    "computer": {
        "pc_number": 2,
        "modem_position": 3,
        "modem_title": "Стол 3",
        "web_url": "http://10.215.17.33",
        "message": None,
        "seats": [
            {
                "position": 2,
                "pc_number": 1,
                "title": "Стол 2",
                "web_url": "http://10.215.17.32",
                "role": "rm3_station1",
                "is_current": False,
                "device_name": "КЛАСС-1",
            },
            {
                "position": 3,
                "pc_number": 2,
                "title": "Стол 3",
                "web_url": "http://10.215.17.33",
                "role": "rm3_station2",
                "is_current": True,
                "device_name": "КЛАСС-2",
            },
        ],
    },
}


def _card_texts(card):
    return [widget.text() for widget in card.findChildren(type(card.title)) if widget.text()]


def test_status_names_only_this_computer():
    text = describe_modem_task(STAR_COMMAND)
    assert "Этот компьютер — ПК № 2" in text
    assert "http://10.215.17.33" in text
    assert "http://10.215.17.32" not in text


def test_status_of_an_extra_computer_shows_the_message():
    extra = {"pc_number": None, "web_url": None, "message": "Мест нет"}
    computer = STAR_COMMAND["computer"] | extra
    assert "Мест нет" in describe_modem_task(STAR_COMMAND | {"computer": computer})


def test_card_shows_this_computer_and_offers_to_switch(qapp):
    card = LabTaskCard()
    picked = []
    card.seat_selected.connect(picked.append)
    card.show_task(STAR_COMMAND)

    assert not card.computer_box.isHidden()
    texts = _card_texts(card)
    assert "Этот компьютер — ПК № 2. Настройте модем «Стол 3» (Star Station № 2)" in texts
    assert any("http://10.215.17.33" in text for text in texts)
    # Веб-интерфейс другой станции и «напарник» из самого себя не показываются.
    assert not any('href="http://10.215.17.32"' in text for text in texts)
    assert not any("Иванов" in text for text in texts)
    assert any("Петров" in text for text in texts)

    (button,) = card.computer_box.findChildren(QPushButton)
    assert "ПК № 1" in button.text() and "КЛАСС-1" in button.text()
    button.click()
    assert picked == [2]


def test_card_without_computer_is_as_before(qapp):
    card = LabTaskCard()
    card.show_task({key: value for key, value in STAR_COMMAND.items() if key != "computer"})
    assert card.computer_box.isHidden()
    assert any("Стол 2" in text for text in _card_texts(card))


def test_role_titles_cover_rm3():
    for titles in (AGENT_TITLES, CARD_TITLES):
        assert titles["rm3_hub"] == "HUB, MF hub"
        assert titles["rm3_station3"] == "Star Station № 3"
        assert titles["rm2_hub"] == "DAMA Hub"
        assert titles["rm2_station1"] == "DAMA Station № 1"


class StubSeatApi(StubModemTaskApi):
    def __init__(self):
        self.chosen = None

    def select_lab_seat(self, position, callback):
        self.chosen = position
        callback(STAR_COMMAND, None)


def test_agent_changes_seat_and_shows_the_new_task(qapp):
    api = StubSeatApi()
    agent = LabAgent(api, router=UnusedRouter())
    tasks, statuses = [], []
    agent.start()
    agent.task_changed.connect(tasks.append)
    agent.status_changed.connect(statuses.append)
    agent.select_seat(3)
    agent.stop()
    assert api.chosen == 3
    assert tasks == [STAR_COMMAND]
    assert any("ПК № 2" in status for status in statuses)


def test_card_in_control_mode_hides_progress(qapp):
    card = LabTaskCard()
    command = {
        **STAR_COMMAND,
        "hint_mode": "control",
        "progress_percent": 0,
        "my_progress_percent": 0,
        "stage_title": None,
    }
    card.show_task(command)
    assert card.eyebrow.text() == "РАБОЧЕЕ МЕСТО · КОНТРОЛЬ"
    assert card.percent.isHidden() and card.progress.isHidden()
    assert "контроля" in card.stage.text()

    # Преподаватель сменил режим на ходу — процент и этап возвращаются.
    card.show_task({**STAR_COMMAND, "hint_mode": "basic", "stage_title": "Site setup"})
    assert card.eyebrow.text() == "РАБОЧЕЕ МЕСТО · БАЗОВЫЕ ПОДСКАЗКИ"
    assert not card.percent.isHidden() and not card.progress.isHidden()
    assert card.stage.text() == "Следующий этап: Site setup"


def test_card_shows_lab_materials_and_requests_download(qapp):
    card = LabTaskCard()
    requested = []
    card.material_requested.connect(requested.append)
    material = {
        "id": 7,
        "title": "Методичка РМ № 3",
        "discipline": "skrrss",
        "description": None,
        "filename": "rm3.pdf",
        "content_type": "application/pdf",
        "size_bytes": 2048,
        "created_at": "2026-11-15T10:00:00Z",
        "lab_key": "rm3",
    }
    card.show_task(STAR_COMMAND | {"materials": [material]})

    texts = _card_texts(card)
    assert "МЕТОДИЧКА ПО РАБОЧЕМУ МЕСТУ" in texts and "Методичка РМ № 3" in texts
    button = next(b for b in card.findChildren(QPushButton) if b.text() == "Открыть")
    button.click()
    assert [m.id for m in requested] == [7]
    card.set_material_busy(True)
    assert not button.isEnabled()


def test_card_without_materials_has_no_materials_block(qapp):
    card = LabTaskCard()
    card.show_task(STAR_COMMAND)
    assert "МЕТОДИЧКА ПО РАБОЧЕМУ МЕСТУ" not in _card_texts(card)
