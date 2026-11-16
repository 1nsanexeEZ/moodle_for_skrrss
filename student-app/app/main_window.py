from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.api_client import ApiClient
from app.config import APP_NAME, APP_VERSION, DEFAULT_SERVER_PORT, RELEASE_DATE
from app.controllers import StudentController
from app.device import device_identity
from app.disciplines import DISCIPLINE_TITLES, Discipline
from app.discovery import ServerDiscovery
from app.labs.agent import LabAgent
from app.models import AttemptState, AvailableTest, Material, StudentSession
from app.netinfo import collect as collect_netinfo
from app.radio.agent import RadioAgent
from app.ui.dashboard_screen import DashboardScreen
from app.ui.discipline_screen import DisciplineScreen
from app.ui.exam_screen import ExamScreen
from app.ui.login_screen import LoginScreen
from app.ui.radio_screen import RadioScreen
from app.ui.resources import app_icon, app_pixmap
from app.ui.styles import SCROLLBAR_STYLES

# Размеры окна в логических пикселях: Qt сам умножает их на масштаб Windows.
PREFERRED_SIZE = (760, 780)
MINIMUM_SIZE = (560, 480)
SCREEN_MARGIN = 24
# Заголовок окна Windows не входит в resize(): оставляем под него место.
TITLE_BAR_RESERVE = 40
# Как часто после входа отправлять адрес, маску и шлюз: курсант меняет их по ходу занятия.
NETINFO_INTERVAL_MS = 60_000


class HeimdallStudentWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.api_client: ApiClient | None = None
        self.controller: StudentController | None = None
        self.discipline: Discipline | None = None
        # Фоновая работа выбранной дисциплины: LabAgent для СКРРСС, RadioAgent для СКРС.
        self.runtime: LabAgent | RadioAgent | None = None
        self.server_url: str | None = None
        self.student_session: StudentSession | None = None
        self.discovery = ServerDiscovery(self)
        self._request_generation = 0

        self.setWindowTitle("Heimdall — студент")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(*MINIMUM_SIZE)

        self.stack = QStackedWidget()
        self.login_screen = LoginScreen(self)
        self.discipline_screen = DisciplineScreen()
        self.dashboard_screen = DashboardScreen()
        self.exam_screen = ExamScreen()
        self.radio_screen = RadioScreen()
        self.login_screen.set_icon(app_pixmap(52))
        self.discipline_screen.set_icon(app_pixmap(46))
        self.dashboard_screen.set_icon(app_pixmap(46))
        for screen in (
            self.login_screen,
            self.discipline_screen,
            self.dashboard_screen,
            self.exam_screen,
            self.radio_screen,
        ):
            self.stack.addWidget(screen)

        self.discipline_screen.discipline_selected.connect(self.choose_discipline)
        self.discipline_screen.logout_requested.connect(self.logout)
        self.discipline_screen.material_requested.connect(self.open_material)
        self.discipline_screen.materials_refresh_requested.connect(self.refresh_materials)
        self.dashboard_screen.start_test.connect(self.open_test)
        self.dashboard_screen.refresh_requested.connect(self.refresh_dashboard)
        self.dashboard_screen.switch_discipline_requested.connect(self.show_discipline_picker)
        self.dashboard_screen.open_station_requested.connect(self.open_station)
        self.dashboard_screen.material_requested.connect(self.open_material)
        self.dashboard_screen.logout_requested.connect(self.logout)
        self.exam_screen.answer_changed.connect(self.save_answer)
        self.exam_screen.submit_requested.connect(self.submit_attempt)
        self.exam_screen.return_requested.connect(self.return_to_dashboard)
        self.radio_screen.return_requested.connect(self.return_from_station)

        self.dashboard_refresh_timer = QTimer(self)
        self.dashboard_refresh_timer.setInterval(15_000)
        self.dashboard_refresh_timer.timeout.connect(self.refresh_dashboard)
        self.netinfo_timer = QTimer(self)
        self.netinfo_timer.setInterval(NETINFO_INTERVAL_MS)
        self.netinfo_timer.timeout.connect(self.send_netinfo)

        # Если экран не вмещает содержимое (ноутбук 1366×768, масштаб 150 % на Full HD), окно
        # прокручивается, а не сжимает поля и кнопки друг на друга.
        self.scroll = QScrollArea()
        self.scroll.setStyleSheet(SCROLLBAR_STYLES)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.stack)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)
        # Версия внизу окна на всех экранах: по ней видно, какая сборка стоит на компьютере.
        self.version_label = QLabel(f"{APP_NAME} {APP_VERSION} от {RELEASE_DATE}")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_label.setStyleSheet(
            "QLabel { color: #8a98ab; background: #eef2f7; font-size: 11px; padding: 3px; }"
        )
        layout.addWidget(self.version_label)
        self.stack.currentChanged.connect(self._fit_stack_to_current)
        self.stack.setCurrentWidget(self.login_screen)
        self._fit_stack_to_current()
        self._fit_to_screen()

    def _fit_stack_to_current(self, _index: int = -1) -> None:
        """Минимальный размер окна — по открытому экрану, а не по самому большому из всех."""
        current = self.stack.currentWidget()
        for index in range(self.stack.count()):
            page = self.stack.widget(index)
            policy = QSizePolicy.Policy.Preferred if page is current else QSizePolicy.Policy.Ignored
            page.setSizePolicy(policy, policy)

    def _fit_to_screen(self) -> None:
        """Окно не больше свободной части экрана: заголовок и кнопки не уходят за край."""
        screen = self.screen()
        if screen is None:
            self.resize(*PREFERRED_SIZE)
            return
        available = screen.availableGeometry()
        width = min(PREFERRED_SIZE[0], available.width() - SCREEN_MARGIN)
        height = min(PREFERRED_SIZE[1], available.height() - SCREEN_MARGIN - TITLE_BAR_RESERVE)
        width = max(width, MINIMUM_SIZE[0])
        height = max(height, MINIMUM_SIZE[1])
        self.resize(width, height)
        self.move(
            available.x() + max(0, (available.width() - width) // 2),
            available.y() + max(0, (available.height() - height - TITLE_BAR_RESERVE) // 2),
        )

    def _connect_api(self, base_url: str) -> None:
        self._request_generation += 1
        self.netinfo_timer.stop()
        if self.controller is not None:
            self.controller.logout()
            self.controller.deleteLater()
        if self.api_client is not None:
            self.api_client.set_access_token(None)
            self.api_client.deleteLater()
        self.server_url = base_url.rstrip("/")
        self.api_client = ApiClient(self.server_url, self)
        self.api_client.set_device(*device_identity())
        self.controller = StudentController(self.api_client, self)
        self.controller.authenticated.connect(self._on_authenticated)
        self.controller.dashboard_loaded.connect(self._on_dashboard_loaded)
        self.controller.attempt_loaded.connect(self._on_attempt_loaded)
        self.controller.attempt_changed.connect(self._on_attempt_changed)
        self.controller.error.connect(self._on_error)
        self.controller.connection_changed.connect(self._on_connection_changed)
        self.controller.materials_loaded.connect(self.discipline_screen.set_materials)
        self.controller.material_busy.connect(self.discipline_screen.set_material_busy)
        self.controller.material_busy.connect(self.dashboard_screen.lab_card.set_material_busy)
        self.controller.material_ready.connect(self._open_material_file)

    def connect_to_server(self) -> None:
        host = self.login_screen.host_edit.text().strip()
        port_text = self.login_screen.port_edit.text().strip()
        if not host or "/" in host or "://" in host or " " in host:
            self.login_screen.set_status("Введите IP-адрес или имя сервера без http://.", True)
            return
        try:
            port = int(port_text)
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.login_screen.set_status("Порт должен быть числом от 1 до 65535.", True)
            return

        host = host.strip("[]")
        host_part = f"[{host}]" if ":" in host else host
        self._check_server(f"http://{host_part}:{port}")

    def search_for_server(self) -> None:
        self.login_screen.set_busy(True)
        self.login_screen.set_status("Ищем Heimdall Server в локальной сети…")

        def discovered(server) -> None:
            self.login_screen.set_busy(False)
            if server is None:
                self.login_screen.set_status(
                    "Сервер не найден. Проверьте, что он запущен в той же сети, "
                    "или введите IP и порт вручную.",
                    True,
                )
                return
            parsed = urlsplit(server.base_url)
            self.login_screen.host_edit.setText(parsed.hostname or "")
            self.login_screen.port_edit.setText(str(parsed.port or DEFAULT_SERVER_PORT))
            self._check_server(server.base_url)

        self.discovery.search(discovered)

    def _check_server(self, base_url: str) -> None:
        self._connect_api(base_url)
        assert self.api_client is not None
        self.login_screen.set_busy(True)
        self.login_screen.set_status(f"Проверяем сервер {base_url}…")
        generation = self._request_generation

        def checked(data: object | None, error: str | None) -> None:
            if generation != self._request_generation:
                return
            self.login_screen.set_busy(False)
            if error:
                self._disconnect_api()
                self.login_screen.set_status(
                    f"Не удалось подключиться. Проверьте адрес и порт. {error}", True
                )
                return
            if not isinstance(data, dict) or data.get("app") != "Heimdall":
                self._disconnect_api()
                self.login_screen.set_status(
                    "По указанному адресу не найден сервер Heimdall.", True
                )
                return
            self.login_screen.show_student_form(base_url)

        self.api_client.check_server(checked)

    def login_student(self) -> None:
        if self.controller is None:
            self.login_screen.set_status("Сначала подключитесь к серверу.", True)
            return
        group_name = self.login_screen.group_edit.text().strip()
        full_name = " ".join(self.login_screen.name_edit.text().split())
        code = self.login_screen.code_edit.text().strip()
        if not group_name or not full_name or not code:
            self.login_screen.set_status("Заполните группу, ФИО и код доступа.", True)
            return
        if len(code) < 4:
            self.login_screen.set_status("Код доступа должен содержать не менее 4 символов.", True)
            return

        self.login_screen.set_busy(True)
        self.login_screen.set_status("Проверяем данные студента…")
        self.controller.authenticate(group_name, full_name, code)

    def _on_authenticated(self, session: StudentSession) -> None:
        self.student_session = session
        self.login_screen.set_busy(False)
        self.send_netinfo()
        self.netinfo_timer.start()
        self.show_discipline_picker()

    def send_netinfo(self) -> None:
        """Адрес, маска и шлюз этого компьютера — во вкладку «Сеть курсантов» кабинета."""
        if self.api_client is None or self.student_session is None:
            self.netinfo_timer.stop()
            return
        # Ошибку не показываем: сведения о сети нужны преподавателю, курсанту они не мешают.
        self.api_client.send_netinfo(collect_netinfo(), lambda _data, _error: None)

    def show_discipline_picker(self) -> None:
        self.dashboard_refresh_timer.stop()
        self._stop_runtime()
        self.discipline_screen.set_status("Выберите дисциплину, по которой будете работать.")
        self.stack.setCurrentWidget(self.discipline_screen)
        self.refresh_materials()

    def refresh_materials(self) -> None:
        if self.controller is not None:
            self.controller.load_materials()

    def _exam_active(self) -> bool:
        attempt_open = self.controller is not None and self.controller.attempt is not None
        return attempt_open or self.stack.currentWidget() is self.exam_screen

    def open_material(self, material: Material) -> None:
        if self.controller is not None and not self._exam_active():
            self.controller.download_material(material)

    def _open_material_file(self, path: Path) -> None:
        # Внешняя программа вышла бы поверх полноэкранного теста.
        if self._exam_active():
            return
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            screen = (
                self.dashboard_screen
                if self.stack.currentWidget() is self.dashboard_screen
                else self.discipline_screen
            )
            screen.set_status("Методичка открыта в отдельной программе.")
        else:
            self._on_error("Не удалось открыть файл: нет подходящей программы.")

    def choose_discipline(self, discipline: Discipline) -> None:
        if self.controller is None or self.student_session is None:
            return
        self.discipline = discipline
        self._stop_runtime()
        self.controller.set_discipline(discipline.value)
        self.dashboard_screen.set_discipline_title(DISCIPLINE_TITLES[discipline])
        self.dashboard_screen.set_station_available(False)
        self.discipline_screen.set_status(
            f"Дисциплина {DISCIPLINE_TITLES[discipline]}: загружаем кабинет…"
        )
        self.controller.load_dashboard()

    def _on_dashboard_loaded(self, tests: list, grades: list) -> None:
        if self.student_session is None or self.discipline is None:
            return
        self.dashboard_screen.render(self.student_session, tests, grades)
        # Обновление по таймеру не должно сбивать открытый экран теста или станции.
        if self.stack.currentWidget() in (
            self.login_screen,
            self.discipline_screen,
            self.dashboard_screen,
        ):
            self.stack.setCurrentWidget(self.dashboard_screen)
            self.dashboard_refresh_timer.start()
        self._start_runtime()

    def _start_runtime(self) -> None:
        if self.runtime is not None or self.discipline is None or self.api_client is None:
            return
        if self.discipline is Discipline.SKRRSS:
            try:
                lab_agent = LabAgent(self.api_client, parent=self)
            except ValueError as error:
                self.dashboard_screen.set_status(
                    f"Не удалось запустить клиент рабочих мест: {error}",
                    is_error=True,
                )
                return
            lab_agent.status_changed.connect(self.dashboard_screen.set_status)
            lab_agent.task_changed.connect(self.dashboard_screen.set_lab_task)
            self.dashboard_screen.lab_card.seat_selected.connect(lab_agent.select_seat)
            self.runtime = lab_agent
        else:
            radio_agent = RadioAgent(self.api_client, parent=self)
            radio_agent.status_changed.connect(self.dashboard_screen.set_status)
            radio_agent.assignment_changed.connect(self.dashboard_screen.set_station_available)
            self.radio_screen.attach(radio_agent)
            self.runtime = radio_agent
        self.runtime.start()

    def _stop_runtime(self) -> None:
        if self.runtime is None:
            return
        self.runtime.stop()
        self.runtime.deleteLater()
        self.runtime = None
        self.dashboard_screen.set_station_available(False)
        self.dashboard_screen.set_lab_task(None)

    def open_station(self) -> None:
        if not isinstance(self.runtime, RadioAgent) or not self.runtime.has_assignment:
            return
        self.dashboard_refresh_timer.stop()
        self.stack.setCurrentWidget(self.radio_screen)

    def return_from_station(self) -> None:
        self.stack.setCurrentWidget(self.dashboard_screen)
        self.dashboard_refresh_timer.start()

    def _on_attempt_loaded(self, state: AttemptState) -> None:
        self._stop_runtime()
        self.dashboard_refresh_timer.stop()
        self._show_attempt_state(state, initial=True)

    def _on_attempt_changed(self, state: AttemptState) -> None:
        if self.stack.currentWidget() is not self.exam_screen:
            return
        if state.status == "locked":
            if not self.exam_screen.is_locked:
                self.exam_screen.show_locked()
        elif state.is_finished:
            self.exam_screen.show_result(state)
            self._leave_exam_mode()  # тест сдан: окно снова обычное, его можно двигать
        elif self.exam_screen.is_locked:
            self._show_attempt_state(state, initial=False)
        else:
            self.exam_screen.update_state(state)

    def _show_attempt_state(self, state: AttemptState, *, initial: bool) -> None:
        if state.status == "locked":
            self.exam_screen.show_locked()
        elif state.is_finished:
            self.exam_screen.show_result(state)
        else:
            self.exam_screen.show_attempt(state, reset=initial)
        self.stack.setCurrentWidget(self.exam_screen)
        if state.is_finished:
            self._leave_exam_mode()
        else:
            self._enter_exam_mode()

    def _enter_exam_mode(self) -> None:
        """Тест идёт: окно на весь экран без рамки."""
        if self.isFullScreen():
            return
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.showFullScreen()

    def _leave_exam_mode(self) -> None:
        """Обычное окно с заголовком посреди экрана.

        Windows после полного экрана без рамки иногда возвращала окно на весь экран с заголовком
        за верхним краем — двигать его было не за что. Поэтому размер и место задаются заново.
        """
        if not self.isFullScreen() and not (self.windowFlags() & Qt.WindowType.FramelessWindowHint):
            return
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)
        self.showNormal()
        self._fit_to_screen()

    def mousePressEvent(self, event) -> None:
        """Окно можно перетащить за любое пустое место, не только за заголовок."""
        handle = self.windowHandle()
        if (
            event.button() == Qt.MouseButton.LeftButton
            and not self.isFullScreen()
            and handle is not None
            and handle.startSystemMove()
        ):
            event.accept()
            return
        super().mousePressEvent(event)

    def open_test(self, test: AvailableTest) -> None:
        if self.controller is None:
            return
        self.dashboard_screen.set_status(f"Открываем тест «{test.test_title}»…")
        self.dashboard_screen.setEnabled(False)
        self.controller.open_attempt(test)

    def save_answer(self, question_id: int, selected_ids, text_value) -> None:
        if self.controller is not None:
            self.exam_screen.set_save_status("Сохраняем ответ…")
            self.controller.save_answer(question_id, selected_ids, text_value)

    def submit_attempt(self) -> None:
        if self.controller is None:
            return
        self.exam_screen.flush_pending_answers()
        self.exam_screen.set_save_status("Сохраняем ответы и завершаем тест…")
        self.exam_screen.set_interaction_enabled(False)
        self.controller.submit_attempt()

    def return_to_dashboard(self) -> None:
        if self.controller is None:
            return
        self.dashboard_refresh_timer.stop()
        self._leave_exam_mode()
        self.stack.setCurrentWidget(self.dashboard_screen)
        self.dashboard_screen.setEnabled(True)
        self.dashboard_screen.set_status("Обновляем список тестов…")
        self.controller.return_to_dashboard()

    def refresh_dashboard(self) -> None:
        if self.controller is not None and self.stack.currentWidget() is self.dashboard_screen:
            self.dashboard_screen.set_status("Обновляем данные…")
            self.controller.load_dashboard()

    def _on_connection_changed(self, ok: bool, message: str) -> None:
        if self.stack.currentWidget() is self.exam_screen:
            self.exam_screen.set_save_status(message, error=not ok)

    def _on_error(self, message: str) -> None:
        if self.stack.currentWidget() is self.exam_screen:
            self.exam_screen.set_save_status(message, error=True)
            if self.controller and self.controller.attempt:
                self.exam_screen.set_interaction_enabled(
                    self.controller.attempt.status == "in_progress"
                )
            return
        if self.stack.currentWidget() is self.dashboard_screen:
            self.dashboard_screen.set_status(message, is_error=True)
            self.dashboard_screen.setEnabled(True)
            return
        if self.stack.currentWidget() is self.radio_screen:
            self.radio_screen.set_status(message, is_error=True)
            return
        if self.stack.currentWidget() is self.discipline_screen:
            self.discipline_screen.set_status(message, is_error=True)
            return
        self.login_screen.set_busy(False)
        self.login_screen.set_status(message, True)

    def logout(self) -> None:
        self.netinfo_timer.stop()
        self._stop_runtime()
        if self.api_client is not None:
            self.api_client.logout()
        if self.controller is not None:
            self.controller.logout()
        self.discipline = None
        self.dashboard_refresh_timer.stop()
        self.student_session = None
        self.discipline_screen.set_materials([])
        self.login_screen.code_edit.clear()
        self.login_screen.code_visibility_action.setChecked(False)
        self.dashboard_screen.setEnabled(True)
        self._leave_exam_mode()
        self.stack.setCurrentWidget(self.login_screen)
        self.login_screen.set_busy(False)
        self.login_screen.set_status("Вы вышли из личного кабинета.")

    def _disconnect_api(self) -> None:
        self._request_generation += 1
        self.netinfo_timer.stop()
        self._stop_runtime()
        if self.controller is not None:
            self.controller.deleteLater()
        if self.api_client is not None:
            self.api_client.deleteLater()
        self.controller = None
        self.api_client = None
        self.server_url = None
        self.discipline = None

    def disconnect_from_server(self) -> None:
        self._disconnect_api()
        self.student_session = None

    def closeEvent(self, event) -> None:
        self.netinfo_timer.stop()
        self._stop_runtime()
        if self.api_client is not None and self.student_session is not None:
            self.api_client.logout()
        event.accept()
