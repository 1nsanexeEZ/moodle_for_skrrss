from app.radio import agent as radio_agent
from app.radio.agent import RadioAgent


class StubApi:
    def __init__(self, command):
        self.command = command
        self.reports = []

    def get_lab_command(self, callback):
        callback(self.command, None)

    def report_lab_observation(self, launch_id, event_type, payload, callback):
        self.reports.append((launch_id, event_type, payload))
        callback({"status": "accepted"}, None)


def _station_command(**overrides):
    command = {
        "launch_id": 9,
        "discipline": "skrs",
        "action": "operate_station",
        "next_poll_after_seconds": 3,
    }
    command.update(overrides)
    return command


def test_radio_agent_takes_station_assignment_and_reports_initial_state(qapp):
    api = StubApi(_station_command())
    agent = RadioAgent(api)
    assignments = []
    agent.assignment_changed.connect(assignments.append)

    agent.start()

    assert assignments == [True]
    assert agent.has_assignment
    launch_id, event_type, payload = api.reports[0]
    assert (launch_id, event_type) == (9, "radio_state")
    assert payload["protocol"] == "radio-emulator"
    assert payload["powered"] is False
    agent.stop()


def test_radio_agent_reports_transmission_with_measured_duration(qapp, monkeypatch):
    api = StubApi(_station_command())
    agent = RadioAgent(api)
    agent.start()
    agent.set_power(True)
    clock = iter([1_000, 2_600])
    monkeypatch.setattr(radio_agent, "_now_ms", lambda: next(clock))

    agent.press_ptt()
    agent.release_ptt()

    assert api.reports[-2][1] == "radio_state"
    launch_id, event_type, payload = api.reports[-1]
    assert (launch_id, event_type) == (9, "radio_tx")
    assert payload == {"frequency_khz": 14_250, "mode": "USB", "duration_ms": 1_600}
    agent.stop()


def test_radio_agent_ignores_modem_assignment_and_sends_nothing(qapp):
    api = StubApi(
        _station_command(
            discipline="skrrss",
            action="collect_observation",
            lab_key="uhp-20x-link-setup",
        )
    )
    agent = RadioAgent(api)
    assignments = []
    agent.assignment_changed.connect(assignments.append)
    statuses = []
    agent.status_changed.connect(statuses.append)

    agent.start()

    assert assignments == []
    assert not agent.has_assignment
    assert api.reports == []
    assert "другой дисциплины" in statuses[-1]
    agent.stop()


def test_radio_agent_waits_while_no_launch_is_running(qapp):
    api = StubApi(None)
    agent = RadioAgent(api)
    statuses = []
    agent.status_changed.connect(statuses.append)

    agent.start()

    assert not agent.has_assignment
    assert statuses[-1] == "Ожидаем, пока преподаватель запустит практическое занятие по радиосвязи."
    agent.stop()
