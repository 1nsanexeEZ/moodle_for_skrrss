from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.config import DEFAULT_SERVER_PORT
from app.ui.resources import eye_icon
from app.ui.styles import APP_STYLES


def _form_grid(rows: list[tuple[str, QWidget]]) -> tuple[QGridLayout, list[QLabel]]:
    """Подписи слева, поля справа; подпись по центру поля по вертикали.

    QFormLayout прижимает подпись к верху строки, и рядом с полем высотой 44 px она «съезжала»
    вверх; в сетке выравнивание по центру ячейки работает при любом шрифте и масштабе.
    """
    grid = QGridLayout()
    grid.setHorizontalSpacing(14)
    grid.setVerticalSpacing(8)
    grid.setColumnStretch(1, 1)
    labels = []
    for row, (text, field) in enumerate(rows):
        label = QLabel(text)
        grid.addWidget(label, row, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(field, row, 1)
        labels.append(label)
    return grid, labels


class LoginScreen(QWidget):
    def __init__(self, app_window):
        super().__init__()
        self.app_window = app_window
        self.setStyleSheet(APP_STYLES)
        self.setObjectName("loginRoot")
        # Без этого корень экрана не рисует фон из стилей, и под ним видна палитра ОС.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        # Плотнее, чем остальные экраны: форма входа целиком влезает в окно при масштабе 125 %
        # на Full HD (около 800 логических пикселей по высоте) без полосы прокрутки.
        outer.setContentsMargins(42, 24, 42, 24)
        outer.setSpacing(14)

        brand_row = QHBoxLayout()
        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(52, 52)
        brand_row.addWidget(self.brand_icon)
        brand_titles = QVBoxLayout()
        brand_titles.setSpacing(2)
        brand_titles.addWidget(QLabel("HEIMDALL", objectName="brandTitle"))
        brand_titles.addWidget(QLabel("СТУДЕНЧЕСКОЕ ПРИЛОЖЕНИЕ", objectName="eyebrow"))
        brand_row.addLayout(brand_titles)
        brand_row.addStretch()
        outer.addLayout(brand_row)

        hero = QFrame(objectName="hero")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(25, 20, 25, 20)
        hero_layout.setSpacing(7)
        hero_layout.addWidget(QLabel("Готов к занятию?", objectName="heroTitle"))
        hero_subtitle = QLabel(
            "Подключитесь к серверу преподавателя, затем войдите по своему коду доступа.",
            objectName="heroSubtitle",
        )
        hero_subtitle.setWordWrap(True)
        hero_layout.addWidget(hero_subtitle)
        outer.addWidget(hero)

        card = QFrame(objectName="formCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 18, 24, 18)
        card_layout.setSpacing(12)
        card_layout.addWidget(QLabel("Подключение к серверу", objectName="sectionTitle"))
        connection_hint = QLabel(
            "Введите IP-адрес и порт, указанные преподавателем.", objectName="subtitle"
        )
        connection_hint.setWordWrap(True)
        card_layout.addWidget(connection_hint)

        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("Например, 192.168.1.15")
        self.port_edit = QLineEdit(str(DEFAULT_SERVER_PORT))
        self.port_edit.setPlaceholderText(str(DEFAULT_SERVER_PORT))
        address_form, address_labels = _form_grid(
            [("IP-адрес сервера", self.host_edit), ("Порт", self.port_edit)]
        )
        card_layout.addLayout(address_form)

        self.connect_button = QPushButton("Подключиться")
        self.connect_button.clicked.connect(self.app_window.connect_to_server)
        connection_actions = QHBoxLayout()
        connection_actions.addStretch()
        self.search_button = QPushButton("Найти автоматически")
        self.search_button.setObjectName("secondary")
        self.search_button.clicked.connect(self.app_window.search_for_server)
        connection_actions.addWidget(self.search_button)
        connection_actions.addWidget(self.connect_button)
        card_layout.addLayout(connection_actions)

        self.student_form = QWidget()
        student_layout = QVBoxLayout(self.student_form)
        student_layout.setContentsMargins(0, 4, 0, 0)
        student_layout.setSpacing(12)
        student_layout.addWidget(QFrame(objectName="divider"))
        student_layout.addWidget(QLabel("Вход студента", objectName="sectionTitle"))
        student_layout.addWidget(
            QLabel("Данные для входа выдаёт преподаватель.", objectName="subtitle")
        )
        self.group_edit = QLineEdit()
        self.group_edit.setPlaceholderText("Например, 333")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Фамилия Имя Отчество")
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("Код из 4 символов")
        self.code_edit.setMaxLength(20)
        self.code_edit.setEchoMode(QLineEdit.EchoMode.Password)
        # Глазик в поле: обучающийся может посмотреть, что набрал, и не ошибиться в коде.
        self.code_visibility_action = self.code_edit.addAction(
            eye_icon(crossed=False), QLineEdit.ActionPosition.TrailingPosition
        )
        self.code_visibility_action.setCheckable(True)
        self.code_visibility_action.setToolTip("Показать код")
        self.code_visibility_action.toggled.connect(self._set_code_visible)
        form, student_labels = _form_grid(
            [("Группа", self.group_edit), ("ФИО", self.name_edit), ("Код доступа", self.code_edit)]
        )
        # Поля обеих форм начинаются с одной вертикали, какой бы ни была ширина подписей.
        label_width = max(label.sizeHint().width() for label in address_labels + student_labels)
        for grid in (address_form, form):
            grid.setColumnMinimumWidth(0, label_width)
        student_layout.addLayout(form)

        action_row = QHBoxLayout()
        self.server_badge = QLabel()
        self.server_badge.setObjectName("fieldHint")
        self.server_badge.setWordWrap(True)
        action_row.addWidget(self.server_badge, 1)
        self.change_server_button = QPushButton("Изменить сервер")
        self.change_server_button.setObjectName("linkButton")
        self.change_server_button.clicked.connect(self.reset_server)
        action_row.addWidget(self.change_server_button)
        self.login_button = QPushButton("Войти в приложение")
        self.login_button.clicked.connect(self.app_window.login_student)
        action_row.addWidget(self.login_button)
        student_layout.addLayout(action_row)
        card_layout.addWidget(self.student_form)
        self.student_form.hide()

        self.status_label = QLabel("Введите адрес сервера, чтобы начать.")
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        card_layout.addWidget(self.status_label)
        outer.addWidget(card)
        outer.addStretch()

    def _set_code_visible(self, visible: bool) -> None:
        self.code_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.code_visibility_action.setIcon(eye_icon(crossed=visible))
        self.code_visibility_action.setToolTip("Скрыть код" if visible else "Показать код")

    def set_icon(self, pixmap) -> None:
        self.brand_icon.setPixmap(pixmap)

    def set_status(self, message: str, is_error: bool = False) -> None:
        self.status_label.setText(message)
        self.status_label.setProperty("error", "true" if is_error else "false")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def set_busy(self, busy: bool) -> None:
        self.connect_button.setEnabled(not busy and not self.student_form.isVisible())
        self.search_button.setEnabled(not busy and not self.student_form.isVisible())
        self.login_button.setEnabled(not busy)
        self.host_edit.setEnabled(not busy and not self.student_form.isVisible())
        self.port_edit.setEnabled(not busy and not self.student_form.isVisible())

    def show_student_form(self, base_url: str) -> None:
        self.student_form.show()
        self.server_badge.setText(f"Подключено · {base_url}")
        self.connect_button.hide()
        self.search_button.hide()
        self.set_status("Сервер найден. Теперь введите данные студента.")

    def reset_server(self) -> None:
        self.student_form.hide()
        self.connect_button.show()
        self.search_button.show()
        self.host_edit.setEnabled(True)
        self.port_edit.setEnabled(True)
        self.group_edit.clear()
        self.name_edit.clear()
        self.code_edit.clear()
        self.app_window.disconnect_from_server()
        self.set_status("Введите адрес другого сервера.")
