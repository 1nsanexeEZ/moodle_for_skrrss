from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from app.api_client import ApiClient
from app.controllers import StudentController
from app.discovery import ServerDiscovery
from app.labs.agent import LabAgent
from app.models import AttemptState, AvailableTest, StudentSession
from app.ui.dashboard_screen import DashboardScreen
from app.ui.exam_screen import ExamScreen
from app.ui.login_screen import LoginScreen
from app.ui.resources import app_icon, app_pixmap


class HeimdallStudentWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.api_client: ApiClient | None = None
        self.controller: StudentController | None = None
        self.lab_agent: LabAgent | None = None
        self.server_url: str | None = None
        self.student_session: StudentSession | None = None
        self.discovery = ServerDiscovery(self)
        self._request_generation = 0

        self.setWindowTitle("Heimdall — студент")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(620, 660)
        self.resize(760, 780)

        self.stack = QStackedWidget(self)
        self.login_screen = LoginScreen(self)
        self.dashboard_screen = DashboardScreen()
        self.exam_screen = ExamScreen()
        self.login_screen.set_icon(app_pixmap(52))
        self.dashboard_screen.set_icon(app_pixmap(46))
        for screen in (self.login_screen, self.dashboard_screen, self.exam_screen):
            self.stack.addWidget(screen)

        self.dashboard_screen.start_test.connect(self.open_test)
        self.dashboard_screen.refresh_requested.connect(self.refresh_dashboard)
        self.dashboard_screen.logout_requested.connect(self.logout)
        self.exam_screen.answer_changed.connect(self.save_answer)
        self.exam_screen.submit_requested.connect(self.submit_attempt)
        self.exam_screen.return_requested.connect(self.return_to_dashboard)

        self.dashboard_refresh_timer = QTimer(self)
        self.dashboard_refresh_timer.setInterval(15_000)
        self.dashboard_refresh_timer.timeout.connect(self.refresh_dashboard)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self.stack.setCurrentWidget(self.login_screen)

    def _connect_api(self, base_url: str) -> None:
        self._request_generation += 1
        if self.controller is not None:
            self.controller.logout()
            self.controller.deleteLater()
        if self.api_client is not None:
            self.api_client.set_access_token(None)
            self.api_client.deleteLater()
        self.server_url = base_url.rstrip("/")
        self.api_client = ApiClient(self.server_url, self)
        self.controller = StudentController(self.api_client, self)
        self.controller.authenticated.connect(self._on_authenticated)
        self.controller.dashboard_loaded.connect(self._on_dashboard_loaded)
        self.controller.attempt_loaded.connect(self._on_attempt_loaded)
        self.controller.attempt_changed.connect(self._on_attempt_changed)
        self.controller.error.connect(self._on_error)
        self.controller.connection_changed.connect(self._on_connection_changed)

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
            self.login_screen.port_edit.setText(str(parsed.port or 8000))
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
        self.login_screen.set_status("Вход подтверждён. Загружаем личный кабинет…")

    def _on_dashboard_loaded(self, tests: list, grades: list) -> None:
        if self.student_session is None:
            return
        self.dashboard_screen.render(self.student_session, tests, grades)
        self.stack.setCurrentWidget(self.dashboard_screen)
        self.dashboard_refresh_timer.start()
        if self.api_client is not None and self.lab_agent is None:
            try:
                self.lab_agent = LabAgent(self.api_client, parent=self)
            except ValueError as error:
                self.dashboard_screen.set_status(
                    f"Не удалось запустить лабораторный клиент: {error}",
                    is_error=True,
                )
                return
            self.lab_agent.status_changed.connect(self.dashboard_screen.set_status)
            self.lab_agent.start()

    def _on_attempt_loaded(self, state: AttemptState) -> None:
        self._stop_lab_agent()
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
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.showFullScreen()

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
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)
        self.showNormal()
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
        self.login_screen.set_busy(False)
        self.login_screen.set_status(message, True)

    def logout(self) -> None:
        self._stop_lab_agent()
        if self.api_client is not None:
            self.api_client.logout()
        if self.controller is not None:
            self.controller.logout()
        self.dashboard_refresh_timer.stop()
        self.student_session = None
        self.login_screen.code_edit.clear()
        self.dashboard_screen.setEnabled(True)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)
        self.showNormal()
        self.stack.setCurrentWidget(self.login_screen)
        self.login_screen.set_busy(False)
        self.login_screen.set_status("Вы вышли из личного кабинета.")

    def _disconnect_api(self) -> None:
        self._request_generation += 1
        self._stop_lab_agent()
        if self.controller is not None:
            self.controller.deleteLater()
        if self.api_client is not None:
            self.api_client.deleteLater()
        self.controller = None
        self.api_client = None
        self.server_url = None

    def disconnect_from_server(self) -> None:
        self._disconnect_api()
        self.student_session = None

    def closeEvent(self, event) -> None:
        self._stop_lab_agent()
        if self.api_client is not None and self.student_session is not None:
            self.api_client.logout()
        event.accept()

    def _stop_lab_agent(self) -> None:
        if self.lab_agent is None:
            return
        self.lab_agent.stop()
        self.lab_agent.deleteLater()
        self.lab_agent = None
