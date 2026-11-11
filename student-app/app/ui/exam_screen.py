from datetime import datetime

from PySide6.QtCore import QElapsedTimer, Qt, QTimer, Signal
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from app.config import CHEAT_BANNER
from app.models import AttemptState, Question
from app.ui.styles import APP_STYLES


class ExamScreen(QWidget):
    answer_changed = Signal(int, object, object)
    submit_requested = Signal()
    return_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet(APP_STYLES)
        self.setObjectName("examRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._option_buttons: list[QAbstractButton] = []
        self._state: AttemptState | None = None
        self._question_index = 0
        self.is_locked = False
        self._elapsed = QElapsedTimer()
        self._remaining_ms = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 30, 40, 30)
        root.setSpacing(18)

        header = QHBoxLayout()
        title_stack = QVBoxLayout()
        self.test_title = QLabel("Тест", objectName="pageTitle")
        self.test_title.setWordWrap(True)
        self.progress_label = QLabel("", objectName="subtitle")
        title_stack.addWidget(self.test_title)
        title_stack.addWidget(self.progress_label)
        header.addLayout(title_stack, 1)
        self.timer_label = QLabel("00:00", objectName="gradeValue")
        self.timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer_label.setMinimumWidth(100)
        header.addWidget(self.timer_label)
        root.addLayout(header)

        self.status_banner = QLabel()
        self.status_banner.setWordWrap(True)
        self.status_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_banner.hide()
        root.addWidget(self.status_banner)

        self.question_card = QFrame(objectName="gradeCard")
        question_layout = QVBoxLayout(self.question_card)
        question_layout.setContentsMargins(28, 25, 28, 28)
        question_layout.setSpacing(20)
        self.question_text = QLabel()
        self.question_text.setWordWrap(True)
        self.question_text.setStyleSheet("font-size: 21px; font-weight: 700; color: #17253a;")
        question_layout.addWidget(self.question_text)
        self.answer_area = QWidget()
        self.answer_layout = QVBoxLayout(self.answer_area)
        self.answer_layout.setContentsMargins(0, 0, 0, 0)
        self.answer_layout.setSpacing(12)
        question_layout.addWidget(self.answer_area)
        # Вопрос и варианты — сверху карточки; свободное место остаётся внизу, а не между ними.
        question_layout.addStretch(1)
        root.addWidget(self.question_card, 1)

        footer = QHBoxLayout()
        self.previous_button = QPushButton("Назад")
        self.previous_button.setObjectName("secondary")
        self.previous_button.clicked.connect(self.previous_question)
        footer.addWidget(self.previous_button)
        footer.addStretch()
        self.save_state = QLabel("Ответы сохраняются автоматически", objectName="subtitle")
        footer.addWidget(self.save_state)
        footer.addStretch()
        self.next_button = QPushButton("Далее")
        self.next_button.clicked.connect(self.next_question)
        footer.addWidget(self.next_button)
        self.submit_button = QPushButton("Завершить тест")
        self.submit_button.clicked.connect(self.confirm_submit)
        footer.addWidget(self.submit_button)
        root.addLayout(footer)

        self._clock = QTimer(self)
        self._clock.setInterval(250)
        self._clock.timeout.connect(self._tick)
        self._banner_clock = QTimer(self)
        self._banner_clock.setInterval(450)
        self._banner_clock.timeout.connect(self._toggle_banner)
        self._banner_phase = False
        self._text_save_timers: dict[int, QTimer] = {}

    def show_attempt(self, state: AttemptState, *, reset: bool = False) -> None:
        self._state = state
        self.is_locked = False
        if reset:
            self._question_index = 0
        self._question_index = min(self._question_index, max(0, len(state.questions) - 1))
        self.test_title.setText(state.test_title)
        self.status_banner.hide()
        self._banner_clock.stop()
        self.question_card.show()
        self._set_answer_enabled(state.status == "in_progress")
        self.previous_button.show()
        self.next_button.show()
        self.submit_button.show()
        self._render_question()

        self.save_state.show()
        if hasattr(self, "return_button"):
            self.return_button.hide()
        self._remaining_from_state(state)

    def _remaining_from_state(self, state: AttemptState) -> None:
        try:
            deadline = datetime.fromisoformat(state.deadline_at.replace("Z", "+00:00"))
            server_now = datetime.fromisoformat(state.server_time.replace("Z", "+00:00"))
            remaining = max(0, int((deadline - server_now).total_seconds() * 1000))
        except ValueError:
            remaining = state.time_limit_sec * 1000
        self._remaining_ms = remaining
        self._elapsed.start()
        self._clock.start()
        self._tick()

    def update_state(self, state: AttemptState) -> None:
        self._state = state
        self._remaining_from_state(state)
        self.save_state.setText("Ответы сохраняются автоматически")

    def set_interaction_enabled(self, enabled: bool) -> None:
        self._set_answer_enabled(enabled)

    def show_locked(self) -> None:
        self.is_locked = True
        self._clock.stop()
        self._set_answer_enabled(False)
        self.previous_button.hide()
        self.next_button.hide()
        self.submit_button.hide()
        self.question_card.hide()
        self.status_banner.setText(
            f"{CHEAT_BANNER}\n\nПопытка приостановлена. Ожидайте решения преподавателя."
        )
        self.status_banner.setStyleSheet(
            "background: #fee2e2; color: #991b1b; border-radius: 16px; "
            "font-size: 25px; font-weight: 700; padding: 40px;"
        )
        self.status_banner.show()
        self._banner_phase = False
        self._banner_clock.start()
        self.timer_label.setText("ПАУЗА")
        self.save_state.setText("Связь с преподавателем активна")

    def show_result(self, state: AttemptState) -> None:
        self._state = state
        self.is_locked = False
        self._clock.stop()
        self._banner_clock.stop()
        self.question_card.hide()
        self.status_banner.setStyleSheet(
            "background: #e9f5f2; color: #14534d; border-radius: 16px; "
            "font-size: 18px; font-weight: 700; padding: 38px;"
        )
        if state.status == "annulled":
            text = "Попытка завершена преподавателем."
        elif state.show_result_to_student and state.grade is not None:
            text = f"Тест завершён\n\nВаша оценка: {state.grade}"
            if state.score is not None and state.max_score is not None:
                text += f"\nБаллы: {state.score:g} из {state.max_score:g}"
        else:
            text = "Ответы переданы преподавателю.\n\nРезультат будет доступен в журнале."
        self.status_banner.setText(text)
        self.status_banner.show()
        self.timer_label.setText("ГОТОВО")
        self.progress_label.setText("Попытка завершена")
        self.previous_button.hide()
        self.next_button.hide()
        self.submit_button.hide()
        self.save_state.setText("")
        self._set_answer_enabled(False)
        self._add_result_button()

    def _add_result_button(self) -> None:
        if hasattr(self, "return_button"):
            self.return_button.show()
            return
        self.return_button = QPushButton("В личный кабинет")
        self.return_button.clicked.connect(self.return_requested.emit)
        self.layout().itemAt(self.layout().count() - 1).layout().addWidget(self.return_button)

    def _toggle_banner(self) -> None:
        self._banner_phase = not self._banner_phase
        background, foreground = (
            ("#fee2e2", "#991b1b") if self._banner_phase else ("#fecaca", "#7f1d1d")
        )
        self.status_banner.setStyleSheet(
            f"background: {background}; color: {foreground}; border-radius: 16px; "
            "font-size: 25px; font-weight: 700; padding: 40px;"
        )

    def _set_answer_enabled(self, enabled: bool) -> None:
        self.previous_button.setEnabled(enabled)
        self.next_button.setEnabled(enabled)
        self.submit_button.setEnabled(enabled)
        self.answer_area.setEnabled(enabled)
        self.submit_button.setEnabled(enabled)

    def _render_question(self) -> None:
        if self._state is None or not self._state.questions:
            self.question_text.setText("В этом тесте пока нет вопросов.")
            self.progress_label.setText("Нет вопросов")
            self._clear_answer_widgets()
            self.submit_button.setEnabled(False)
            self.next_button.setEnabled(False)
            return

        question = self._state.questions[self._question_index]
        self.progress_label.setText(
            f"Вопрос {self._question_index + 1} из {len(self._state.questions)}"
            f"  ·  {question.points} балл(а)"
        )
        self.question_text.setText(question.text)
        self._clear_answer_widgets()

        if question.type == "single":
            group = QButtonGroup(self.answer_area)
            for option in question.options:
                button = QRadioButton()
                group.addButton(button, option.id)
                self._add_option(button, option.text)
                button.setChecked(option.id in question.selected_option_ids)
            group.idToggled.connect(
                lambda option_id, checked, q=question: self._single_changed(q, option_id, checked)
            )
        elif question.type == "multiple":
            for option in question.options:
                button = QCheckBox()
                button.setChecked(option.id in question.selected_option_ids)
                button.toggled.connect(lambda _checked, q=question: self._multiple_changed(q))
                button.setProperty("option_id", option.id)
                self._add_option(button, option.text)
        else:
            line = QLineEdit(question.text_value)
            line.setPlaceholderText(
                "Введите число" if question.type == "number" else "Введите ответ"
            )
            if question.type == "number":
                line.setValidator(QDoubleValidator(line))
            line.textChanged.connect(lambda text, q=question: self._schedule_text_save(q, text))
            self.answer_layout.addWidget(line)

        self.previous_button.setEnabled(self._question_index > 0)
        self.next_button.setEnabled(self._question_index < len(self._state.questions) - 1)

    def _add_option(self, button: QAbstractButton, text: str) -> None:
        """Вариант ответа: переключатель и подпись, которая переносится по словам.

        У QRadioButton и QCheckBox текст в одну строку: длинный вариант раздвигал экран теста
        шире монитора, особенно при масштабе 125–150 %, где ширина в логических пикселях меньше.
        """
        row = QWidget(self.answer_area)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        label = _OptionLabel(text, button)
        button.setAccessibleName(text)
        # Переключатель — по центру первой строки подписи.
        button.setMinimumHeight(label.fontMetrics().lineSpacing())
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(label, 1)
        self._option_buttons.append(button)
        self.answer_layout.addWidget(row)

    def _clear_answer_widgets(self) -> None:
        self._option_buttons = []
        while self.answer_layout.count():
            item = self.answer_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _single_changed(self, question: Question, option_id: int, checked: bool) -> None:
        if checked:
            self.answer_changed.emit(question.id, [option_id], None)

    def _multiple_changed(self, question: Question) -> None:
        selected = [
            int(button.property("option_id"))
            for button in self._option_buttons
            if isinstance(button, QCheckBox) and button.isChecked()
        ]
        self.answer_changed.emit(question.id, selected, None)

    def _schedule_text_save(self, question: Question, text: str) -> None:
        timer = self._text_save_timers.get(question.id)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(
                lambda q=question, t=timer: self.answer_changed.emit(
                    q.id, None, t.property("answer_text")
                )
            )
            self._text_save_timers[question.id] = timer
        timer.setProperty("answer_text", text)
        timer.start(400)

    def previous_question(self) -> None:
        if self._state and self._question_index > 0:
            self._question_index -= 1
            self._render_question()

    def next_question(self) -> None:
        if self._state and self._question_index < len(self._state.questions) - 1:
            self._question_index += 1
            self._render_question()

    def confirm_submit(self) -> None:
        answer = QMessageBox.question(
            self,
            "Завершить тест?",
            "После отправки изменить ответы будет нельзя. Завершить тест?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.submit_requested.emit()

    def flush_pending_answers(self) -> None:
        for question_id, timer in self._text_save_timers.items():
            if timer.isActive():
                timer.stop()
                self.answer_changed.emit(question_id, None, timer.property("answer_text"))

    def set_save_status(self, text: str, error: bool = False) -> None:
        self.save_state.setText(text)
        self.save_state.setStyleSheet("color: #b54748;" if error else "")

    def _tick(self) -> None:
        if not self._elapsed.isValid():
            return
        remaining = max(0, self._remaining_ms - self._elapsed.elapsed())
        seconds = remaining // 1000
        self.timer_label.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")
        if remaining == 0:
            self._clock.stop()
            self.submit_requested.emit()


class _OptionLabel(QLabel):
    """Подпись варианта ответа: щелчок по тексту выбирает вариант, как у обычной кнопки."""

    def __init__(self, text: str, button: QAbstractButton) -> None:
        super().__init__(text)
        self._button = button
        # Варианты пишет преподаватель: показываем как есть, без HTML.
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        # Первая строка текста — вровень с переключателем, даже если строке дали лишнюю высоту.
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._button.isEnabled():
            self._button.click()
        super().mouseReleaseEvent(event)
