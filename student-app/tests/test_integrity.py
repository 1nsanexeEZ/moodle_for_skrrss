"""Контроль честности на тесте: когда сообщать о попытке списать и что делает окно теста."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent

from app.integrity import (
    BLOCKED_KEYS,
    CLOSE_ATTEMPT,
    FOCUS_LOST,
    MINIMIZED,
    VK_ESCAPE,
    VK_F4,
    VK_LWIN,
    VK_TAB,
    IntegrityMonitor,
    Violation,
    WindowSnapshot,
    is_blocked_key,
)
from app.main_window import HeimdallStudentWindow

OK = WindowSnapshot(is_active=True, is_minimized=False, is_full_screen=True)
AWAY = WindowSnapshot(is_active=False, is_minimized=False, is_full_screen=True)


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def armed_monitor() -> tuple[IntegrityMonitor, Clock]:
    clock = Clock()
    monitor = IntegrityMonitor(clock, arming_grace=1.5, confirm_delay=0.4)
    monitor.update_status("in_progress")
    monitor.arm()
    clock.now += 2
    return monitor, clock


def test_short_focus_blink_is_not_reported():
    monitor, clock = armed_monitor()
    assert monitor.evaluate(AWAY) is None
    clock.now += 0.2
    assert monitor.evaluate(OK) is None
    clock.now += 0.5
    assert monitor.evaluate(AWAY) is None


def test_one_report_per_episode_and_retry_after_failed_delivery():
    monitor, clock = armed_monitor()
    monitor.evaluate(AWAY)
    clock.now += 0.5
    violation = monitor.evaluate(AWAY)
    assert violation is not None and violation.type == FOCUS_LOST
    clock.now += 1
    assert monitor.evaluate(AWAY) is None  # отправка ещё идёт
    monitor.report_completed(False)
    assert monitor.evaluate(AWAY) is not None  # не доставлено — повтор
    monitor.report_completed(True)
    assert monitor.evaluate(AWAY) is None  # тот же эпизод


def test_no_reports_while_locked_and_new_episode_after_continue():
    monitor, clock = armed_monitor()
    monitor.evaluate(AWAY)
    clock.now += 0.5
    assert monitor.evaluate(AWAY) is not None
    monitor.report_completed(True)
    monitor.update_status("locked")
    assert monitor.explicit(Violation(BLOCKED_KEYS, "")) is None
    monitor.update_status("in_progress")
    assert monitor.evaluate(AWAY) is None
    clock.now += 0.5
    assert monitor.evaluate(AWAY) is not None


def test_minimized_wins_and_grace_after_arming():
    clock = Clock()
    monitor = IntegrityMonitor(clock, arming_grace=1.5, confirm_delay=0.4)
    monitor.update_status("in_progress")
    monitor.arm()
    minimized = WindowSnapshot(is_active=False, is_minimized=True, is_full_screen=False)
    monitor.evaluate(minimized)
    clock.now += 0.5
    assert monitor.evaluate(minimized) is None  # окно ещё разворачивается
    clock.now += 1.5
    violation = monitor.evaluate(minimized)
    assert violation is not None and violation.type == MINIMIZED


def test_blocked_keys():
    assert is_blocked_key(VK_TAB, alt=True, ctrl=False)
    assert not is_blocked_key(VK_TAB, alt=False, ctrl=False)
    assert is_blocked_key(VK_LWIN, alt=False, ctrl=False)
    assert is_blocked_key(VK_ESCAPE, alt=False, ctrl=True)
    assert is_blocked_key(VK_F4, alt=True, ctrl=False)
    assert not is_blocked_key(0x41, alt=False, ctrl=True)  # Ctrl+A в ответе


class FakeController:
    def __init__(self) -> None:
        self.reports: list[str] = []
        self.attempt = type("Attempt", (), {"status": "in_progress"})()

    def report_violation(self, event_type, description, done) -> None:
        self.reports.append(event_type)
        done(True)


def test_exam_window_cannot_be_closed_and_reports_it(qapp):
    window = HeimdallStudentWindow()
    controller = FakeController()
    window.controller = controller  # type: ignore[assignment]
    window.integrity = IntegrityMonitor(arming_grace=0)
    window.integrity.update_status("in_progress")
    window._enter_exam_mode()
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert window.integrity_timer.isActive()

    event = QCloseEvent()
    window.closeEvent(event)
    assert not event.isAccepted()
    assert controller.reports == [CLOSE_ATTEMPT]

    window._leave_exam_mode()
    assert not window.integrity_timer.isActive()
    assert not window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    event = QCloseEvent()
    window.closeEvent(event)
    assert event.isAccepted()
