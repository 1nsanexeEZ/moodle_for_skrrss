"""Клиент эмулятора станции: получает назначение и передаёт состояние станции на сервер."""

import time
from datetime import UTC, datetime

from PySide6.QtCore import QObject, QTimer, Signal

from app.api_client import ApiClient
from app.config import LAB_POLL_INTERVAL_MS
from app.disciplines import Discipline
from app.radio.station import RadioStation


def _now_ms() -> int:
    return int(time.monotonic() * 1000)


class RadioAgent(QObject):
    """Опрашивает назначение; пока станция назначена, отправляет её состояние и передачи."""

    status_changed = Signal(str)
    assignment_changed = Signal(bool)

    def __init__(self, api: ApiClient, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.api = api
        self.station = RadioStation()
        self._timer = QTimer(self)
        self._timer.setInterval(LAB_POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._poll)
        self._running = False
        self._request_inflight = False
        self._generation = 0
        self._poll_interval_ms = LAB_POLL_INTERVAL_MS
        self._launch_id: int | None = None
        self._last_message = ""

    @property
    def has_assignment(self) -> bool:
        return self._launch_id is not None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._emit("Эмулятор станции запущен; ожидаем задание преподавателя.")
        self._poll()

    def stop(self) -> None:
        self._running = False
        self._generation += 1
        self._timer.stop()
        self._request_inflight = False
        self._set_assignment(None)
        self._emit("Эмулятор станции остановлен.")

    # --- Управление станцией с экрана ---

    def set_power(self, on: bool) -> None:
        self.station.set_power(on)
        self._report_state()

    def tune(self, frequency_khz: int) -> None:
        self.station.tune(frequency_khz)
        self._report_state()

    def set_mode(self, mode: str) -> None:
        self.station.set_mode(mode)
        self._report_state()

    def press_ptt(self) -> None:
        if self.station.press_ptt(_now_ms()):
            self._report_state()

    def release_ptt(self) -> None:
        transmission = self.station.release_ptt(_now_ms())
        self._report_state()
        if transmission is not None and self._launch_id is not None:
            self._send(self._launch_id, "radio_tx", transmission.payload(), "передачу")

    # --- Опрос назначения ---

    def _poll(self) -> None:
        if not self._running or self._request_inflight:
            return
        self._request_inflight = True
        generation = self._generation
        self.api.get_lab_command(lambda data, error: self._handle_command(generation, data, error))

    def _handle_command(self, generation: int, data: object | None, error: str | None) -> None:
        if generation != self._generation or not self._running:
            return
        if error:
            self._emit(f"Связь с лабораторным сервером потеряна: {error}")
            self._finish_cycle()
            return
        if data is None:
            self._set_assignment(None)
            self._emit("Ожидаем, пока преподаватель запустит радиолабораторную.")
            self._finish_cycle()
            return
        if not isinstance(data, dict):
            self._emit("Сервер прислал неизвестную команду.")
            self._finish_cycle()
            return
        if data.get("discipline") != Discipline.SKRS or data.get("action") != "operate_station":
            self._set_assignment(None)
            self._emit(
                "Назначена лабораторная другой дисциплины. Переключите дисциплину на СКРРСС."
            )
            self._finish_cycle()
            return

        try:
            launch_id = int(data["launch_id"])
            poll_seconds = int(data.get("next_poll_after_seconds", 3))
        except (KeyError, TypeError, ValueError):
            self._emit("Сервер прислал неполное задание станции.")
            self._finish_cycle()
            return
        if launch_id <= 0:
            self._emit("Сервер прислал некорректный запуск лабораторной.")
            self._finish_cycle()
            return

        self._poll_interval_ms = min(max(poll_seconds, 1), 60) * 1000
        if launch_id != self._launch_id:
            self._set_assignment(launch_id)
            self._report_state()
            self._emit("Станция назначена: включите питание и настройте частоту.")
        self._finish_cycle()

    def _set_assignment(self, launch_id: int | None) -> None:
        if launch_id == self._launch_id:
            return
        self._launch_id = launch_id
        self.assignment_changed.emit(launch_id is not None)

    def _finish_cycle(self) -> None:
        self._request_inflight = False
        if self._running:
            self._timer.start(self._poll_interval_ms)

    # --- Отправка на сервер ---

    def _report_state(self) -> None:
        if self._launch_id is None:
            return
        payload = self.station.snapshot(datetime.now(UTC).isoformat())
        self._send(self._launch_id, "radio_state", payload, "состояние станции")

    def _send(self, launch_id: int, event_type: str, payload: dict, what: str) -> None:
        generation = self._generation

        def reported(_data: object | None, error: str | None) -> None:
            if generation != self._generation or not self._running:
                return
            if error:
                self._emit(f"Не удалось передать {what}: {error}")

        self.api.report_lab_observation(launch_id, event_type, payload, reported)

    def _emit(self, message: str) -> None:
        # Одно и то же сообщение не показываем подряд: опрос идёт каждые несколько секунд.
        if message != self._last_message:
            self._last_message = message
            self.status_changed.emit(message)
