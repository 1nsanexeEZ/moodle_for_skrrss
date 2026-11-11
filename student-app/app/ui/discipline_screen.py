from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.disciplines import DISCIPLINE_HINTS, DISCIPLINE_TITLES, Discipline
from app.material_files import format_file_size
from app.models import Material
from app.ui.styles import APP_STYLES


class DisciplineScreen(QWidget):
    """Первый экран после входа: выбор дисциплины и методички."""

    discipline_selected = Signal(object)
    logout_requested = Signal()
    material_requested = Signal(object)
    materials_refresh_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet(APP_STYLES)
        self.setObjectName("disciplineRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._material_buttons: list[QPushButton] = []
        self._material_busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 26, 34, 30)
        outer.setSpacing(18)

        header = QHBoxLayout()
        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(46, 46)
        header.addWidget(self.brand_icon)
        heading = QVBoxLayout()
        heading.setSpacing(1)
        heading.addWidget(QLabel("Выбор дисциплины", objectName="pageTitle"))
        heading_hint = QLabel(
            "Тесты и практические занятия будут относиться к выбранной дисциплине",
            objectName="subtitle",
        )
        heading_hint.setWordWrap(True)
        heading.addWidget(heading_hint)
        header.addLayout(heading, 1)
        self.logout_button = QPushButton("Выйти")
        self.logout_button.setObjectName("secondary")
        self.logout_button.clicked.connect(self.logout_requested.emit)
        header.addWidget(self.logout_button)
        outer.addLayout(header)

        for discipline in Discipline:
            card = QFrame()
            card.setObjectName("formCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 14, 18, 14)
            details = QVBoxLayout()
            details.setSpacing(3)
            details.addWidget(QLabel(DISCIPLINE_TITLES[discipline], objectName="sectionTitle"))
            hint = QLabel(DISCIPLINE_HINTS[discipline], objectName="subtitle")
            hint.setWordWrap(True)
            details.addWidget(hint)
            row.addLayout(details, 1)
            button = QPushButton("Выбрать")
            button.clicked.connect(
                lambda _checked=False, value=discipline: self.discipline_selected.emit(value)
            )
            row.addWidget(button)
            outer.addWidget(card)

        materials_card = QFrame(objectName="gradeCard")
        materials_layout = QVBoxLayout(materials_card)
        materials_layout.setContentsMargins(20, 14, 20, 14)
        materials_layout.setSpacing(8)
        materials_header = QHBoxLayout()
        materials_header.addWidget(QLabel("Методички", objectName="sectionTitle"))
        materials_header.addStretch()
        self.materials_refresh_button = QPushButton("Обновить")
        self.materials_refresh_button.setObjectName("secondary")
        self.materials_refresh_button.clicked.connect(self.materials_refresh_requested.emit)
        materials_header.addWidget(self.materials_refresh_button)
        materials_layout.addLayout(materials_header)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.materials_list_layout = QVBoxLayout(container)
        self.materials_list_layout.setContentsMargins(0, 0, 0, 0)
        self.materials_list_layout.setSpacing(8)
        scroll.setWidget(container)
        materials_layout.addWidget(scroll, 1)
        outer.addWidget(materials_card, 1)
        self.set_materials([])

        self.status_label = QLabel("Готово", objectName="subtitle")
        self.status_label.setWordWrap(True)
        outer.addWidget(self.status_label)

    def set_icon(self, pixmap) -> None:
        self.brand_icon.setPixmap(pixmap)

    def set_materials(self, materials: list[Material]) -> None:
        while self.materials_list_layout.count():
            item = self.materials_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # deleteLater сработает лишь на следующем цикле событий: прячем сразу.
                widget.hide()
                widget.deleteLater()
        self._material_buttons = []

        if not materials:
            empty = QLabel("Преподаватель пока не добавил методичек.")
            empty.setObjectName("emptyState")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.materials_list_layout.addWidget(empty)
            return

        for material in materials:
            self.materials_list_layout.addWidget(self._material_row(material))
        self.materials_list_layout.addStretch()

    def _material_row(self, material: Material) -> QFrame:
        card = QFrame()
        card.setObjectName("formCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 10, 14, 10)
        details = QVBoxLayout()
        details.setSpacing(3)
        title = QLabel(material.title, objectName="sectionTitle")
        discipline = DISCIPLINE_TITLES.get(material.discipline, material.discipline)
        hint = f"{discipline} · {format_file_size(material.size_bytes)}"
        if material.description:
            hint = f"{hint} · {material.description}"
        subtitle = QLabel(hint, objectName="subtitle")
        for label in (title, subtitle):
            # Текст приходит с сервера: никакой HTML-разметки в подписях.
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            details.addWidget(label)
        row.addLayout(details, 1)
        button = QPushButton("Открыть")
        button.setEnabled(not self._material_busy)
        button.clicked.connect(
            lambda _checked=False, value=material: self.material_requested.emit(value)
        )
        row.addWidget(button)
        self._material_buttons.append(button)
        return card

    def set_material_busy(self, busy: bool) -> None:
        """Пока файл скачивается, новые не запускаем."""
        self._material_busy = busy
        for button in self._material_buttons:
            button.setEnabled(not busy)
        if busy:
            self.set_status("Скачиваем методичку…")

    def set_status(self, text: str, is_error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #b54748;" if is_error else "")
