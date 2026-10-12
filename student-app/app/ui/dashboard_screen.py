from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.styles import APP_STYLES


class DashboardScreen(QWidget):
    def __init__(self, app_window):
        super().__init__()
        self.app_window = app_window
        self.setStyleSheet(APP_STYLES)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(24, 20, 24, 20)
        self.main_layout.setSpacing(16)

        top = QHBoxLayout()
        self.student_title = QLabel("Студент")
        self.student_title.setStyleSheet("font-size: 28px; font-weight: 700;")
        top.addWidget(self.student_title)
        top.addStretch()
        self.logout_button = QPushButton("Выйти")
        self.logout_button.clicked.connect(self.app_window.logout)
        top.addWidget(self.logout_button)
        self.main_layout.addLayout(top)

        info_card = QFrame()
        info_card.setObjectName("card")
        info_card_layout = QVBoxLayout(info_card)
        info_card_layout.setContentsMargins(18, 14, 18, 14)

        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet("line-height: 1.5; color: #cbd5e1;")
        info_card_layout.addWidget(self.info_label)
        self.main_layout.addWidget(info_card)

        grades_label = QLabel("Оценки")
        grades_label.setStyleSheet("font-size: 18px; font-weight: 700;")
        self.main_layout.addWidget(grades_label)

        self.grades_list = QListWidget()
        self.main_layout.addWidget(self.grades_list)

    def render(self, session, grades):
        self.student_title.setText(session.full_name)
        self.info_label.setText(
            f"Группа: {session.group_name}\n"
            f"Код доступа: {session.code}\n"
            f"ID студента: {session.student_id}"
        )

        self.grades_list.clear()
        if not grades:
            self.grades_list.addItem("Оценок пока нет")
            return

        for grade in grades:
            text = (
                f"[{grade['value']}] {grade['title']} — "
                f"{grade['source_type']}"
            )
            self.grades_list.addItem(text)
