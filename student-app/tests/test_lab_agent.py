from app.labs.agent import LabAgent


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
    assert statuses[-1] == "Лабораторные данные отправлены преподавателю."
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
