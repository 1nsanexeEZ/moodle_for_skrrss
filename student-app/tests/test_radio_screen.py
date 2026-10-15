from app.radio.agent import RadioAgent
from app.ui.radio_screen import RadioScreen


class StubApi:
    def __init__(self, command):
        self.command = command
        self.reports = []

    def get_lab_command(self, callback):
        callback(self.command, None)

    def report_lab_observation(self, launch_id, event_type, payload, callback):
        self.reports.append((launch_id, event_type, payload))
        callback({"status": "accepted"}, None)


ASSIGNED = {
    "launch_id": 9,
    "discipline": "skrs",
    "action": "operate_station",
    "next_poll_after_seconds": 3,
}


def test_radio_screen_drives_the_station_through_the_agent(qapp):
    api = StubApi(ASSIGNED)
    agent = RadioAgent(api)
    agent.start()
    screen = RadioScreen()
    screen.attach(agent)
    assert screen.power_button.isEnabled()

    screen.power_button.setChecked(True)
    screen.frequency_box.setValue(7_100)
    screen.mode_box.setCurrentText("LSB")
    screen.ptt_button.pressed.emit()
    screen.ptt_button.released.emit()

    assert agent.station.powered
    assert agent.station.frequency_khz == 7_100
    assert agent.station.mode == "LSB"
    assert api.reports[-1][1] == "radio_tx"
    assert api.reports[-1][2]["frequency_khz"] == 7_100
    agent.stop()


def test_radio_screen_is_locked_without_assignment(qapp):
    agent = RadioAgent(StubApi(None))
    agent.start()
    screen = RadioScreen()
    screen.attach(agent)

    assert not screen.power_button.isEnabled()
    assert not screen.ptt_button.isEnabled()
    agent.stop()
