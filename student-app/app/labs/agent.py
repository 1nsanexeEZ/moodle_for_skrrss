from PySide6.QtCore import QObject, QTimer, Signal

from app.api_client import ApiClient
from app.config import LAB_POLL_INTERVAL_MS
from app.labs.router_client import RouterClient

ROLE_TITLES = {
    "hub": "центр, DAMA hub",
    "station": "станция, DAMA station",
    "rm2_hub": "центр, DAMA hub",
    "rm2_inroute": "inroute, DAMA inroute",
    "rm2_station1": "станция № 1, DAMA station",
    "rm2_station2": "станция № 2, DAMA station",
    "rm3_hub": "центр, MF hub",
    "rm3_station1": "станция № 1, Star station",
    "rm3_station2": "станция № 2, Star station",
    "rm3_station3": "станция № 3, Star station",
}


def _describe_computer(command: dict, computer: dict) -> str:
    """РМ № 3, курсант со станциями: только то, что делать на этом компьютере."""
    parts = [f"Идёт практическое занятие «{command.get('lab_title', '')}»."]
    if computer.get("pc_number"):
        where = f"«{computer.get('modem_title', 'модем')}»"
        if url := computer.get("web_url"):
            where += f" — {url}"
        parts.append(f"Этот компьютер — ПК № {computer['pc_number']}, модем {where}.")
    elif message := computer.get("message"):
        parts.append(str(message))
    parts.append("Настраивайте модем по этому адресу, не по 192.168.222.222.")
    return " ".join(parts)


def describe_modem_task(command: dict) -> str:
    """Лабораторная с модемами: какой модем настраивает студент и где его веб-интерфейс.

    Модемы опрашивает сервер, а студент работает в браузере. Адрес из справочника у каждого
    модема свой, а заводской 192.168.222.222 одинаковый у всех модемов на коммутаторе.
    """
    computer = command.get("computer")
    if isinstance(computer, dict):
        return _describe_computer(command, computer)
    modems = [modem for modem in command.get("modems") or [] if isinstance(modem, dict)]

    def name(modem: dict) -> str:
        # В DAMA преподаватель назначает модему роль: центр или станция.
        role = ROLE_TITLES.get(modem.get("role") or "")
        return f"«{modem.get('title', 'модем')}»" + (f" ({role})" if role else "")

    def where(modem: dict) -> str:
        url = modem.get("web_url")
        return name(modem) + (f" — {url}" if url else "")

    yours = [modem for modem in modems if modem.get("is_yours")]
    parts = [f"Идёт практическое занятие «{command.get('lab_title', '')}»."]
    if len(yours) == 1:
        parts.append(f"Ваш модем {where(yours[0])}.")
    elif yours:
        parts.append(f"Ваши модемы: {', '.join(where(modem) for modem in yours)}.")
    for modem in modems:
        if not modem.get("is_yours"):
            partner = modem.get("student_name") or "напарник"
            parts.append(f"Напарник: {partner}, модем {name(modem)}.")
    parts.append("Настраивайте модем по этому адресу, не по 192.168.222.222.")
    return " ".join(parts)


def _poll_interval_ms(command: dict) -> int:
    """Интервал следующего опроса из задания сервера: от 1 до 60 секунд."""
    try:
        seconds = int(command.get("next_poll_after_seconds", 3))
    except (TypeError, ValueError):
        seconds = 3
    return min(max(seconds, 1), 60) * 1000


class LabAgent(QObject):
    """Опрос backend и оборудования по event loop Qt; сетевые операции не блокируют UI."""

    status_changed = Signal(str)
    # Задание лабораторной с модемами (команда configure_modem) или None, если её нет.
    task_changed = Signal(object)

    def __init__(
        self,
        api: ApiClient,
        router: RouterClient | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.api = api
        self.router = router or RouterClient(parent=self)
        self._timer = QTimer(self)
        self._timer.setInterval(LAB_POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._poll)
        self._running = False
        self._request_inflight = False
        self._poll_interval_ms = LAB_POLL_INTERVAL_MS
        self._generation = 0

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.status_changed.emit("Клиент практических занятий запущен; ожидаем задание преподавателя.")
        self._poll()

    def stop(self) -> None:
        self._running = False
        self._generation += 1
        self._timer.stop()
        self._request_inflight = False
        self.status_changed.emit("Клиент практических занятий остановлен.")

    def select_seat(self, position: int) -> None:
        """Курсант выбрал другое место: этот компьютер берётся за другую станцию."""
        if not self._running:
            return
        generation = self._generation
        self.api.select_lab_seat(
            position, lambda data, error: self._handle_seat(generation, data, error)
        )

    def _handle_seat(self, generation: int, data: object | None, error: str | None) -> None:
        if generation != self._generation or not self._running:
            return
        if error:
            self.status_changed.emit(f"Не удалось сменить компьютер: {error}")
        elif isinstance(data, dict):
            self.task_changed.emit(data)
            self.status_changed.emit(describe_modem_task(data))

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
            self.status_changed.emit(f"Связь с сервером потеряна: {error}")
            self._finish_cycle()
            return
        if data is None:
            self._poll_interval_ms = LAB_POLL_INTERVAL_MS
            self.task_changed.emit(None)
            self.status_changed.emit("Ожидаем, пока преподаватель запустит практическое занятие.")
            self._finish_cycle()
            return
        if isinstance(data, dict) and data.get("action") == "configure_modem":
            # Модемы опрашивает сервер: клиенту читать нечего, опрос держит студента на связи.
            self._poll_interval_ms = _poll_interval_ms(data)
            self.task_changed.emit(data)
            self.status_changed.emit(describe_modem_task(data))
            self._finish_cycle()
            return
        self.task_changed.emit(None)
        if not isinstance(data, dict) or data.get("action") != "collect_observation":
            self.status_changed.emit("Сервер прислал неизвестную команду занятия.")
            self._finish_cycle()
            return

        try:
            launch_id = int(data["launch_id"])
            poll_seconds = int(data.get("next_poll_after_seconds", 3))
        except (KeyError, TypeError, ValueError):
            self.status_changed.emit("Сервер прислал неполное задание.")
            self._finish_cycle()
            return
        if launch_id <= 0:
            self.status_changed.emit("Сервер прислал некорректный запуск занятия.")
            self._finish_cycle()
            return

        self._poll_interval_ms = min(max(poll_seconds, 1), 60) * 1000
        self.status_changed.emit(
            "Получено задание. Запрашиваем состояние лабораторного устройства…"
        )
        self.router.fetch_status(
            lambda payload, router_error: self._handle_observation(
                generation, launch_id, payload, router_error
            )
        )

    def _handle_observation(
        self,
        generation: int,
        launch_id: int,
        payload: dict | None,
        router_error: str | None,
    ) -> None:
        if generation != self._generation or not self._running:
            return
        if router_error:
            self.status_changed.emit(f"Лабораторное устройство недоступно: {router_error}")
            event_type = "router_unreachable"
            observation = {"error": router_error[:500]}
        elif payload is not None:
            event_type = (
                "uhp_status" if payload.get("protocol") == "uhp20x" else "router_observation"
            )
            self.status_changed.emit(
                "Состояние устройства получено; отправляем отчёт преподавателю."
            )
            observation = payload
        else:
            self.status_changed.emit("Устройство вернуло пустое состояние.")
            event_type = "router_unreachable"
            observation = {"error": "Устройство вернуло пустое состояние"}

        self.api.report_lab_observation(
            launch_id,
            event_type,
            observation,
            lambda _data, error: self._report_finished(generation, event_type, error),
        )

    def _report_finished(self, generation: int, event_type: str, error: str | None) -> None:
        if generation != self._generation or not self._running:
            return
        if error:
            self.status_changed.emit(f"Не удалось передать отчёт: {error}")
        elif event_type == "router_unreachable":
            self.status_changed.emit("Отчёт об ошибке устройства передан преподавателю.")
        else:
            self.status_changed.emit("Данные отправлены преподавателю.")
        self._finish_cycle()

    def _finish_cycle(self) -> None:
        self._request_inflight = False
        if self._running:
            self._timer.start(self._poll_interval_ms)
