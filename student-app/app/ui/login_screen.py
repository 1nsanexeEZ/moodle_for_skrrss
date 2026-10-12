from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.config import AppConfig
from app.ui.styles import APP_STYLES


class LoginScreen(QWidget):
    def __init__(self, app_window):
        super().__init__()
        self.app_window = app_window
        self.setStyleSheet(APP_STYLES)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(32, 24, 32, 24)
        self.main_layout.setSpacing(20)

        title = QLabel("Heimdall — вход студента")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignCenter)
        self.main_layout.addWidget(title)

        subtitle = QLabel("Подключение к серверу и выбор студента")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        self.main_layout.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("card")
        card.setProperty("class", "card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 20, 22, 20)
        card_layout.setSpacing(16)

        form_layout = QFormLayout()
        form_layout.setLabelAlignment(Qt.AlignRight)
        form_layout.setHorizontalSpacing(14)
        form_layout.setVerticalSpacing(14)

        self.host_edit = QLineEdit()
        self.port_edit = QLineEdit("8000")
        self.login_edit = QLineEdit("demo")
        self.password_edit = QLineEdit("demo-pass-123")
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.group_combo = QComboBox()
        self.group_combo.setPlaceholderText("Сначала подключитесь к серверу")
        self.group_combo.currentIndexChanged.connect(self.app_window.on_group_changed)
        self.student_combo = QComboBox()
        self.student_combo.setPlaceholderText("Сначала выберите группу")
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("Введите 4 символа")
        self.code_edit.setMaxLength(4)
        self.code_edit.setEchoMode(QLineEdit.Password)

        form_layout.addRow("IP сервера", self.host_edit)
        form_layout.addRow("Порт", self.port_edit)
        form_layout.addRow("Логин преподавателя", self.login_edit)
        form_layout.addRow("Пароль", self.password_edit)
        form_layout.addRow("Группа", self.group_combo)
        form_layout.addRow("Студент", self.student_combo)
        form_layout.addRow("Код доступа", self.code_edit)
        card_layout.addLayout(form_layout)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.connect_button = QPushButton("Подключиться")
        self.connect_button.clicked.connect(self.app_window.connect_to_server)
        buttons.addWidget(self.connect_button)
        self.login_button = QPushButton("Войти")
        self.login_button.clicked.connect(self.app_window.validate_student_access)
        buttons.addWidget(self.login_button)
        card_layout.addLayout(buttons)

        self.status_label = QLabel("Готово к подключению")
        self.status_label.setObjectName("subtitle")
        self.status_label.setWordWrap(True)
        card_layout.addWidget(self.status_label)

        self.main_layout.addWidget(card)

        self.load_defaults()

    def load_defaults(self):
        self.host_edit.setText(AppConfig().server_host)
        self.port_edit.setText(str(AppConfig().server_port))
        self.login_edit.setText(AppConfig().teacher_login)
        self.password_edit.setText(AppConfig().teacher_password)

    def set_status(self, text: str, is_error: bool = False):
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #fca5a5;" if is_error else "color: #94a3b8;")

    def set_group_options(self, groups):
        self.group_combo.clear()
        self.group_combo.addItem("Выберите группу", None)
        for group in groups:
            self.group_combo.addItem(group["name"], group["id"])
        self.student_combo.clear()
        self.student_combo.addItem("Выберите студента", None)

    def set_student_options(self, students):
        self.student_combo.clear()
        self.student_combo.addItem("Выберите студента", None)
        for student in students:
            self.student_combo.addItem(student["full_name"], student["id"])

    def show_error(self, message: str):
        QMessageBox.critical(self, "Ошибка", message)
