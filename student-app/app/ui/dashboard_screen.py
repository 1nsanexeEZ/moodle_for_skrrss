from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.models import AvailableTest, Grade, StudentSession
from app.ui.lab_task_card import LabTaskCard
from app.ui.styles import APP_STYLES

# Больше — прокрутка внутри списка; меньше оценок — список по их высоте, место отдаётся тестам.
GRADES_MAX_HEIGHT = 160


class DashboardScreen(QWidget):
    start_test = Signal(object)
    refresh_requested = Signal()
    logout_requested = Signal()
    switch_discipline_requested = Signal()
    open_emulator_requested = Signal()
    material_requested = Signal(object)

    def __init__(self):
        super().__init__()
        self.setStyleSheet(APP_STYLES)
        self.setObjectName("dashboardRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 26, 34, 30)
        outer.setSpacing(18)

        header = QHBoxLayout()
        # Отступ между кнопками меньше, чем между блоками экрана: шапка с «Дисциплина: СКРРСС»
        # помещается в окно 760 px без переноса заголовка.
        header.setSpacing(10)
        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(46, 46)
        header.addWidget(self.brand_icon)
        heading = QVBoxLayout()
        heading.setSpacing(1)
        for text, name in (
            ("Личный кабинет", "pageTitle"),
            ("Heimdall · приложение студента", "subtitle"),
        ):
            # В узком окне заголовок переносится, а не обрезается кнопками справа.
            label = QLabel(text, objectName=name)
            label.setWordWrap(True)
            heading.addWidget(label)
        header.addLayout(heading, 1)
        self.refresh_button = QPushButton("Обновить")
        self.refresh_button.setObjectName("secondary")
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        header.addWidget(self.refresh_button)
        self.discipline_button = QPushButton("Дисциплина")
        self.discipline_button.setObjectName("secondary")
        self.discipline_button.clicked.connect(self.switch_discipline_requested.emit)
        header.addWidget(self.discipline_button)
        self.logout_button = QPushButton("Выйти")
        self.logout_button.setObjectName("secondary")
        self.logout_button.clicked.connect(self.logout_requested.emit)
        header.addWidget(self.logout_button)
        outer.addLayout(header)

        summary = QFrame(objectName="summaryCard")
        summary_layout = QHBoxLayout(summary)
        summary_layout.setContentsMargins(22, 17, 22, 17)
        identity = QVBoxLayout()
        identity.setSpacing(4)
        identity.addWidget(QLabel("СТУДЕНТ", objectName="eyebrow"))
        self.student_name = QLabel("—", objectName="pageTitle")
        # Длинное ФИО переносится, а не раздвигает окно шире экрана.
        self.student_name.setWordWrap(True)
        identity.addWidget(self.student_name)
        self.group_label = QLabel("Группа —", objectName="subtitle")
        identity.addWidget(self.group_label)
        summary_layout.addLayout(identity, 1)
        self.grade_count = QLabel("0", objectName="gradeValue")
        self.grade_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        summary_layout.addWidget(self.grade_count)
        summary_layout.addWidget(QLabel("оценок", objectName="subtitle"))
        outer.addWidget(summary)

        # Только в СКРС: эмулятор открывается сам при выборе дисциплины, кнопка — открыть снова.
        self.emulator_button = QPushButton("Открыть эмулятор Р-161А-2М")
        self.emulator_button.clicked.connect(self.open_emulator_requested.emit)
        self.emulator_button.hide()
        outer.addWidget(self.emulator_button)

        # Задание лабораторной с модемами: видно, пока идёт лабораторная.
        self.lab_card = LabTaskCard()
        self.lab_card.material_requested.connect(self.material_requested.emit)
        self.lab_card.hide()
        self._has_tests = False
        outer.addWidget(self.lab_card, 3)

        self.test_card = test_card = QFrame(objectName="gradeCard")
        test_layout = QVBoxLayout(test_card)
        test_layout.setContentsMargins(20, 16, 20, 14)
        test_layout.setSpacing(8)
        test_header = QHBoxLayout()
        test_header.addWidget(QLabel("Доступные тесты", objectName="sectionTitle"))
        test_header.addStretch()
        self.test_hint = QLabel("", objectName="subtitle")
        test_header.addWidget(self.test_hint)
        test_layout.addLayout(test_header)
        self.test_scroll = QScrollArea()
        self.test_scroll.setWidgetResizable(True)
        self.test_container = QWidget()
        self.test_list_layout = QVBoxLayout(self.test_container)
        self.test_list_layout.setContentsMargins(0, 0, 0, 0)
        self.test_list_layout.setSpacing(8)
        self.test_scroll.setWidget(self.test_container)
        test_layout.addWidget(self.test_scroll, 1)
        outer.addWidget(test_card, 1)

        self.grades_card = grades_card = QFrame(objectName="gradeCard")
        grades_layout = QVBoxLayout(grades_card)
        grades_layout.setContentsMargins(20, 14, 20, 12)
        grades_layout.setSpacing(8)
        grades_layout.addWidget(QLabel("Последние оценки", objectName="sectionTitle"))
        self.grades_list = QListWidget()
        self.grades_list.setMaximumHeight(GRADES_MAX_HEIGHT)
        # Оценки только для чтения: щелчок не подсвечивает строку и не дёргает список к ней.
        # Прокрутка — плавная, а не рывком на целую строку.
        self.grades_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.grades_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.grades_list.setAutoScroll(False)
        self.grades_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        grades_layout.addWidget(self.grades_list)
        outer.addWidget(grades_card)

        self.status_label = QLabel("Готово", objectName="subtitle")
        # В лабораторной с модемами здесь адрес модема: строка длинная, адрес можно скопировать.
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        outer.addWidget(self.status_label)

    def set_icon(self, pixmap) -> None:
        self.brand_icon.setPixmap(pixmap)

    def render(
        self, session: StudentSession, tests: list[AvailableTest], grades: list[Grade]
    ) -> None:
        self.student_name.setText(session.full_name)
        self.group_label.setText(f"Группа {session.group_name}")
        self.grade_count.setText(str(len(grades)))
        self.set_tests(tests)
        self.set_status("Данные обновлены")
        self.grades_list.clear()
        if not grades:
            empty = QListWidgetItem("Оценок пока нет")
            empty.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setFlags(empty.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.grades_list.addItem(empty)
        else:
            for grade in grades[:5]:
                text = f"{grade.value}  ·  {grade.title}"
                item = QListWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                if grade.comment:
                    item.setToolTip(grade.comment)
                self.grades_list.addItem(item)
        self._fit_grades_list()

    def _fit_grades_list(self) -> None:
        """Высота списка оценок — по строкам: при масштабе 150 % пустое место списка не сжимает
        соседний список тестов до одной строки."""
        grades = self.grades_list
        rows = sum(grades.sizeHintForRow(row) for row in range(grades.count()))
        grades.setMaximumHeight(min(GRADES_MAX_HEIGHT, rows + 2 * grades.frameWidth()))

    def set_tests(self, tests: list[AvailableTest]) -> None:
        self._has_tests = bool(tests)
        self._fit_lab_layout()
        while self.test_list_layout.count():
            item = self.test_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not tests:
            self.test_hint.setText("")
            empty = QLabel("Пока нет тестов, запущенных для вашей группы.")
            empty.setObjectName("emptyState")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.test_list_layout.addWidget(empty)
            return

        self.test_hint.setText(f"{len(tests)} доступно")
        for test in tests:
            card = QFrame()
            card.setObjectName("formCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 10, 14, 10)
            details = QVBoxLayout()
            details.setSpacing(3)
            title = QLabel(test.test_title, objectName="sectionTitle")
            description = test.description or f"{test.question_count} вопросов"
            if test.attempt_status == "in_progress":
                description += " · можно продолжить"
            elif test.attempt_status == "locked":
                description += " · ожидайте преподавателя"
            subtitle = QLabel(description, objectName="subtitle")
            for label in (title, subtitle):
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                details.addWidget(label)
            row.addLayout(details, 1)
            if test.attempt_status in ("submitted", "timed_out", "annulled"):
                button_text = "Посмотреть результат"
            elif test.attempt_status == "in_progress":
                button_text = "Продолжить"
            else:
                button_text = "Начать тест"
            button = QPushButton(button_text)
            button.setEnabled(True)
            if test.attempt_status == "locked":
                button.setText("Ожидать решения")
            button.clicked.connect(lambda _checked=False, t=test: self.start_test.emit(t))
            row.addWidget(button)
            self.test_list_layout.addWidget(card)
        self.test_list_layout.addStretch()

    def set_discipline_title(self, title: str) -> None:
        self.discipline_button.setText(f"Дисциплина: {title}")

    def set_emulator_available(self, available: bool) -> None:
        self.emulator_button.setVisible(available)

    def set_lab_task(self, command: dict | None) -> None:
        """Задание лабораторной с модемами или None, когда лабораторная не идёт."""
        if command is None:
            self.lab_card.hide()
        else:
            self.lab_card.show_task(command)
            self.lab_card.show()
        self._fit_lab_layout()

    def _fit_lab_layout(self) -> None:
        """Пока идёт лабораторная, место — заданию: оценки и пустой список тестов прячутся."""
        lab = not self.lab_card.isHidden()
        self.grades_card.setVisible(not lab)
        self.test_card.setVisible(not lab or self._has_tests)

    def set_status(self, text: str, is_error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #b54748;" if is_error else "")
