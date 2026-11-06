from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.disciplines import DISCIPLINE_HINTS, DISCIPLINE_TITLES, Discipline
from app.ui.styles import APP_STYLES


class DisciplineScreen(QWidget):
    """Первый экран после входа: студент выбирает, по какой дисциплине работать."""

    discipline_selected = Signal(object)
    logout_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet(APP_STYLES)
        self.setObjectName("disciplineRoot")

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
        heading.addWidget(
            QLabel(
                "Тесты и практические занятия будут относиться к выбранной дисциплине",
                objectName="subtitle",
            )
        )
        header.addLayout(heading)
        header.addStretch()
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
            details.addWidget(QLabel(DISCIPLINE_HINTS[discipline], objectName="subtitle"))
            row.addLayout(details, 1)
            button = QPushButton("Выбрать")
            button.clicked.connect(
                lambda _checked=False, value=discipline: self.discipline_selected.emit(value)
            )
            row.addWidget(button)
            outer.addWidget(card)

        outer.addStretch()
        self.status_label = QLabel("Готово", objectName="subtitle")
        outer.addWidget(self.status_label)

    def set_icon(self, pixmap) -> None:
        self.brand_icon.setPixmap(pixmap)

    def set_status(self, text: str, is_error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #b54748;" if is_error else "")
