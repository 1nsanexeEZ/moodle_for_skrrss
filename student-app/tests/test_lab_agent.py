from app.labs.agent import LabAgent, describe_modem_task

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
    assert any("<b>1 410 000 кГц</b>" in text for text in texts)
    steps = next(text for text in texts if "<ol" in text)
    assert "<b>Site setup</b><br>– Слева нажмите «Site setup».<br>– Нажмите Apply." in steps
    assert "<b>Save config</b></li>" in steps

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
    assert "«Стол 1» (центр, DAMA hub) — http://h" in text
    assert "«Стол 2» (inroute, DAMA inroute) — http://i" in text
    assert "Напарник: Сидоров, модем «Стол 3» (станция № 1, DAMA station)" in text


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
