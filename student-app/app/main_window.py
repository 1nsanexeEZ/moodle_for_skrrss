from PySide6.QtWidgets import QMessageBox, QStackedWidget, QVBoxLayout, QWidget

from app.api_client import ApiClient
from app.config import AppConfig
from app.models import StudentSession
from app.ui.dashboard_screen import DashboardScreen
from app.ui.login_screen import LoginScreen


class HeimdallStudentWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.current_session: StudentSession | None = None

        self.resize(860, 620)
        self.setWindowTitle("Heimdall Student")

        self.stack = QStackedWidget(self)
        self.login_screen = LoginScreen(self)
        self.dashboard_screen = DashboardScreen(self)
        self.stack.addWidget(self.login_screen)
        self.stack.addWidget(self.dashboard_screen)
        self.stack.setCurrentWidget(self.login_screen)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

    def set_api_client(self, base_url: str):
        self.api_client = ApiClient(base_url)

    def connect_to_server(self):
        host = self.login_screen.host_edit.text().strip()
        port_text = self.login_screen.port_edit.text().strip()
        login = self.login_screen.login_edit.text().strip()
        password = self.login_screen.password_edit.text()

        if not host:
            self.login_screen.set_status("Укажите IP сервера", True)
            return

        try:
            port = int(port_text or 8000)
        except ValueError:
            self.login_screen.set_status("Порт должен быть числом", True)
            return

        self.config = AppConfig.from_values(host, port, login, password)
        self.set_api_client(self.config.base_url)

        try:
            self.api_client.login_teacher(self.config.teacher_login, self.config.teacher_password)
            groups = self.api_client.get_groups()
        except RuntimeError as exc:
            self.login_screen.set_status(str(exc), True)
            return

        self.login_screen.set_group_options(groups)
        self.login_screen.set_status(f"Подключено к {self.config.base_url}. Выберите группу и студента.")

    def _group_id(self):
        return self.login_screen.group_combo.currentData()

    def _student_id(self):
        return self.login_screen.student_combo.currentData()

    def on_group_changed(self):
        group_id = self._group_id()
        if group_id is None:
            self.login_screen.set_student_options([])
            return
        try:
            students = self.api_client.get_group_students(int(group_id))
        except RuntimeError as exc:
            self.login_screen.show_error(str(exc))
            return
        self.login_screen.set_student_options(students)

    def validate_student_access(self):
        student_id = self._student_id()
        if student_id is None:
            self.login_screen.set_status("Сначала выберите студента", True)
            return

        code = self.login_screen.code_edit.text().strip()
        if len(code) != 4:
            self.login_screen.set_status("Код доступа должен содержать 4 символа", True)
            return

        try:
            student = self.api_client.get_student(int(student_id))
        except RuntimeError as exc:
            self.login_screen.set_status(str(exc), True)
            return

        if str(student["code"]).upper() != code.upper():
            self.login_screen.set_status("Неверный код доступа", True)
            return

        group_name = self.login_screen.group_combo.currentText()
        self.current_session = StudentSession(
            student_id=int(student["id"]),
            group_id=int(student["group"]["id"]),
            full_name=student["full_name"],
            code=str(student["code"]),
            group_name=group_name,
        )

        try:
            grades = self.api_client.get_student_grades(self.current_session.student_id)
        except RuntimeError as exc:
            QMessageBox.critical(self, "Ошибка", str(exc))
            grades = []

        self.dashboard_screen.render(self.current_session, grades)
        self.stack.setCurrentWidget(self.dashboard_screen)
        self.login_screen.set_status("Вход выполнен успешно")

    def logout(self):
        self.current_session = None
        self.login_screen.code_edit.clear()
        self.stack.setCurrentWidget(self.login_screen)
        self.login_screen.set_status("Вы вышли из аккаунта")

    def show_error(self, message: str):
        QMessageBox.critical(self, "Ошибка", message)
