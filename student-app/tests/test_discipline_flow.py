import pytest
from PySide6.QtCore import QObject, Signal

from app import main_window
from app.disciplines import Discipline
from app.main_window import HeimdallStudentWindow
from app.models import StudentSession

SESSION = StudentSession(
    access_token="token",
    student_id=2,
    group_id=3,
    full_name="Иванов Иван Иванович",
    group_name="333",
    expires_at="2026-10-14T12:00:00+00:00",
)


class FakeBridge(QObject):
    status_changed = Signal(str)
    started = 0

    def start(self):
        FakeBridge.started += 1

    def stop(self):
        pass


@pytest.fixture(autouse=True)
def no_browser_or_ports(monkeypatch):
    """В тестах браузер не открываем и сетевые порты не занимаем."""
    opened = []
    FakeBridge.started = 0
    monkeypatch.setattr(main_window, "open_emulator_page", lambda: opened.append(1))
    monkeypatch.setattr(main_window, "AirBridge", FakeBridge)
    return opened


class FakeController:
    def __init__(self):
        self.disciplines = []
        self.loads = 0
        self.attempt = None

    def set_discipline(self, discipline):
        self.disciplines.append(discipline)

    def load_dashboard(self):
        self.loads += 1

    def load_materials(self):
        pass

    def logout(self):
        pass

    def return_to_dashboard(self):
        pass


def test_login_shows_discipline_picker_before_dashboard(qapp):
    window = HeimdallStudentWindow()
    window.controller = FakeController()

    window._on_authenticated(SESSION)

    assert window.stack.currentWidget() is window.discipline_screen
    assert window.controller.loads == 0
    window.close()


def test_choosing_discipline_loads_dashboard_for_that_discipline(qapp):
    window = HeimdallStudentWindow()
    window.controller = FakeController()
    window._on_authenticated(SESSION)

    window.discipline_screen.discipline_selected.emit(Discipline.SKRS)

    assert window.discipline is Discipline.SKRS
    assert window.controller.disciplines == ["skrs"]
    assert window.controller.loads == 1
    window.close()


def test_choosing_skrs_opens_emulator_and_starts_air_bridge(qapp, no_browser_or_ports):
    window = HeimdallStudentWindow()
    window.controller = FakeController()
    window._on_authenticated(SESSION)

    window.discipline_screen.discipline_selected.emit(Discipline.SKRS)

    assert no_browser_or_ports == [1]
    assert isinstance(window.runtime, FakeBridge)
    assert FakeBridge.started == 1
    assert not window.dashboard_screen.emulator_button.isHidden()
    # Кабинет загрузился — мост тот же, эмулятор второй раз не открывается.
    window._on_dashboard_loaded([], [])
    assert FakeBridge.started == 1
    assert no_browser_or_ports == [1]
    window.close()


def test_skrrss_does_not_open_emulator(qapp, no_browser_or_ports):
    window = HeimdallStudentWindow()
    window.controller = FakeController()
    window._on_authenticated(SESSION)

    window.discipline_screen.discipline_selected.emit(Discipline.SKRRSS)

    assert no_browser_or_ports == []
    assert window.dashboard_screen.emulator_button.isHidden()
    window.close()


def test_errors_are_shown_on_the_screen_the_student_is_on(qapp):
    window = HeimdallStudentWindow()
    window.controller = FakeController()
    window._on_authenticated(SESSION)

    window._on_error("Сервер недоступен")

    assert window.discipline_screen.status_label.text() == "Сервер недоступен"
    window.close()
