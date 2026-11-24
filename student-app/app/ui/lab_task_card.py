from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.material_files import format_file_size
from app.models import Material

ROLE_TITLES = {
    "hub": "центр, DAMA hub",
    "station": "станция, DAMA station",
    "rm2_hub": "DAMA Hub",
    "rm2_inroute": "DAMA Inroute",
    "rm2_station1": "DAMA Station № 1",
    "rm2_station2": "DAMA Station № 2",
    "rm3_hub": "HUB, MF hub",
    "rm3_station1": "Star Station № 1",
    "rm3_station2": "Star Station № 2",
    "rm3_station3": "Star Station № 3",
}

PROGRESS_STYLE = """
QProgressBar { background: #e8edf3; border: none; border-radius: 4px; max-height: 8px; }
QProgressBar::chunk { background: #138d85; border-radius: 4px; }
"""

# Режим подсказок запуска (сервер, services/hint_modes): подпись над названием занятия.
HINT_MODE_TITLES = {
    "training": "ОБУЧЕНИЕ",
    "basic": "БАЗОВЫЕ ПОДСКАЗКИ",
    "control": "КОНТРОЛЬ",
}

CONTROL_NOTE = "Режим контроля: выполните задание сами. Результат проверит преподаватель."

COMPUTER_STYLE = """
QFrame#labComputer { background: #e7f4f2; border-radius: 8px; }
QLabel#labComputerTitle { color: #20324b; font-size: 18px; font-weight: 700; }
"""

# Задание по блокам: цель, модемы, затем модем за модемом — параметры таблицей и шаги карточками.
TASK_STYLE = """
QWidget#labTaskBody { background: #ffffff; }
QFrame#taskGoal { background: #e7f4f2; border: 1px solid #c8e6e2; border-radius: 12px; }
QFrame#taskModems { background: #f1f6fd; border: 1px solid #dbe6f4; border-radius: 12px; }
QFrame#taskMaterials { background: #fff8eb; border: 1px solid #f1e0bd; border-radius: 12px; }
QLabel#materialName { color: #3d2f12; font-size: 13px; font-weight: 700; }
QLabel#materialMeta { color: #8a7650; font-size: 12px; }
QLabel#taskBlockEyebrow { color: #5f8fa0; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
QLabel#taskGoalText { color: #17354a; font-size: 14px; }
QFrame#taskSection { background: #ffffff; border: 1px solid #e1e8f0; border-radius: 14px; }
QFrame#taskSectionHead { background: #10253b; border-top-left-radius: 13px;
    border-top-right-radius: 13px; }
QLabel#taskSectionTitle { color: #ffffff; font-size: 15px; font-weight: 700; }
QLabel#taskSectionMeta { color: #a9bbcf; font-size: 12px; }
QFrame#taskParams { background: #f6f9fc; border: 1px solid #e6ecf3; border-radius: 10px; }
QLabel#paramName { color: #6b7a90; font-size: 13px; }
QLabel#paramValue { color: #10253b; font-size: 14px; font-weight: 700; }
QFrame#paramDivider { background: #e6ecf3; min-height: 1px; max-height: 1px; }
QFrame#taskStep { background: #fbfcfe; border: 1px solid #e6ecf3; border-radius: 10px; }
QLabel#stepNumber { background: #138d85; color: #ffffff; border-radius: 13px;
    font-size: 13px; font-weight: 700; min-width: 26px; max-width: 26px;
    min-height: 26px; max-height: 26px; }
QLabel#stepHead { color: #15253a; font-size: 14px; font-weight: 700; }
QLabel#stepBullet { color: #138d85; font-size: 14px; font-weight: 700; }
QLabel#stepAction { color: #2a3b52; font-size: 13px; }
QLabel#taskSubhead { color: #97abc1; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
"""


def _modem_line(modem: dict) -> str:
    """«Стол 1» (станция, DAMA station) — http://… со ссылкой, которую можно открыть."""
    role = ROLE_TITLES.get(modem.get("role") or "")
    text = f"«{escape(str(modem.get('title', 'модем')))}»" + (f" ({role})" if role else "")
    url = modem.get("web_url")
    if url:
        text += f' — <a href="{escape(url)}">{escape(url)}</a>'
    return text


class LabTaskCard(QFrame):
    """Задание лабораторной с модемами: свой модем и напарник, что настроить и процент пары.

    Задание присылает сервер (`configure_modem`); карточка видна, пока идёт лабораторная. На РМ № 3
    обучающийся со станциями видит задание только этого компьютера и может указать, что это
    другой ПК.
    """

    # Место модема в группе, которое обучающийся выбрал для этого компьютера.
    seat_selected = Signal(int)
    # Методичка рабочего места: скачать и открыть.
    material_requested = Signal(object)

    def __init__(self) -> None:
        super().__init__(objectName="gradeCard")
        self._content = ""
        self._material_buttons: list[QPushButton] = []
        self._material_busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.eyebrow = QLabel("РАБОЧЕЕ МЕСТО", objectName="eyebrow")
        title_box.addWidget(self.eyebrow)
        self.title = QLabel("", objectName="sectionTitle")
        self.title.setWordWrap(True)
        title_box.addWidget(self.title)
        header.addLayout(title_box, 1)
        # Крупно — свой процент (проверки своего модема), под ним — процент всей пары.
        percent_box = QVBoxLayout()
        percent_box.setSpacing(0)
        self.percent = QLabel("0 %", objectName="gradeValue")
        self.percent.setToolTip("Ваш процент — по проверкам вашего модема")
        percent_box.addWidget(self.percent, 0, Qt.AlignmentFlag.AlignRight)
        self.pair_percent = QLabel("", objectName="subtitle")
        percent_box.addWidget(self.pair_percent, 0, Qt.AlignmentFlag.AlignRight)
        header.addLayout(percent_box)
        layout.addLayout(header)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setStyleSheet(PROGRESS_STYLE)
        layout.addWidget(self.progress)
        self.stage = QLabel("", objectName="subtitle")
        self.stage.setWordWrap(True)
        layout.addWidget(self.stage)

        # Вне прокрутки: что делать на этом компьютере, видно всегда.
        self.computer_box = QFrame(objectName="labComputer")
        self.computer_box.setStyleSheet(COMPUTER_STYLE)
        self.computer_layout = QVBoxLayout(self.computer_box)
        self.computer_layout.setContentsMargins(12, 10, 12, 10)
        self.computer_layout.setSpacing(6)
        self.computer_box.hide()
        layout.addWidget(self.computer_box)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget(objectName="labTaskBody")
        body.setStyleSheet(TASK_STYLE)
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(0, 4, 8, 4)
        self.body.setSpacing(12)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

    def show_task(self, command: dict) -> None:
        self.title.setText(str(command.get("lab_title", "")))
        mode = str(command.get("hint_mode") or "training")
        self.eyebrow.setText(
            f"РАБОЧЕЕ МЕСТО · {HINT_MODE_TITLES.get(mode, HINT_MODE_TITLES['training'])}"
        )
        # Контроль: процента и следующего этапа нет — по ним можно подбирать настройку.
        control = mode == "control"
        for widget in (self.percent, self.pair_percent, self.progress):
            widget.setVisible(not control)
        if control:
            self.stage.setText(CONTROL_NOTE)
        else:
            self._show_progress(command)
        # Задание за лабораторную не меняется: пересобираем текст, только если оно другое, —
        # иначе каждые 10 секунд сбрасывалась бы прокрутка.
        content = repr(
            (
                command.get("task"),
                command.get("modems"),
                command.get("computer"),
                command.get("materials"),
            )
        )
        if content != self._content:
            self._content = content
            self._fill_body(command)

    def _show_progress(self, command: dict) -> None:
        pair = int(command.get("progress_percent") or 0)
        mine = command.get("my_progress_percent")
        mine = pair if mine is None else int(mine)
        self.percent.setText(f"Вы: {mine} %")
        self.pair_percent.setText(f"пара: {pair} %")
        self.progress.setValue(mine)
        if command.get("pair_status") == "completed":
            self.stage.setText("Пара выполнила задание. Можно показать результат преподавателю.")
        elif stage := command.get("stage_title"):
            self.stage.setText(f"Следующий этап: {stage}")
        else:
            self.stage.setText("Сервер ещё не проверил модемы пары.")

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if widget := item.widget():
                widget.deleteLater()
            elif inner := item.layout():
                while inner.count():
                    if child := inner.takeAt(0).widget():
                        child.deleteLater()

    def _label(self, text: str, name: str = "", rich: bool = False) -> QLabel:
        label = QLabel(text, objectName=name)
        label.setWordWrap(True)
        label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
            if rich
            else Qt.TextInteractionFlag.TextSelectableByMouse
        )
        if rich:
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setOpenExternalLinks(True)
        return label

    def _fill_computer(self, computer: dict | None) -> None:
        self._clear_layout(self.computer_layout)
        self.computer_box.setVisible(computer is not None)
        if computer is None:
            return
        number = computer.get("pc_number")
        if number:
            modem = computer.get("modem_title", "")
            title = (
                f"Этот компьютер — ПК № {number}. Настройте модем «{modem}» "
                f"(Star Station № {number})"
            )
        else:
            title = str(computer.get("message") or "Выберите модем этого компьютера")
        self.computer_layout.addWidget(self._label(title, "labComputerTitle"))
        if url := computer.get("web_url"):
            link = f'Ваш модем: <a href="{escape(str(url))}">{escape(str(url))}</a>'
            self.computer_layout.addWidget(self._label(link, rich=True))
        seats = [s for s in computer.get("seats") or [] if isinstance(s, dict)]
        others = [seat for seat in seats if not seat.get("is_current")]
        if not others:
            return
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(
            QLabel("Это другой компьютер:" if number else "Выберите место:", objectName="subtitle")
        )
        for seat in others:
            row.addWidget(self._seat_button(seat))
        row.addStretch()
        self.computer_layout.addLayout(row)

    def _seat_button(self, seat: dict) -> QPushButton:
        text = f"ПК № {seat.get('pc_number')} — «{seat.get('title', '')}»"
        if seat.get("device_name"):
            text += f" (сейчас {seat['device_name']})"
        button = QPushButton(text, objectName="secondary")
        position = int(seat.get("position") or 0)
        button.clicked.connect(lambda: self.seat_selected.emit(position))
        return button

    def _fill_body(self, command: dict) -> None:
        self._clear_layout(self.body)
        computer = command.get("computer") if isinstance(command.get("computer"), dict) else None
        self._fill_computer(computer)
        task = command.get("task") if isinstance(command.get("task"), dict) else None
        if task and task.get("goal"):
            goal = self._block("taskGoal", "ЦЕЛЬ")
            goal.layout().addWidget(self._label(str(task["goal"]), "taskGoalText"))
            self.body.addWidget(goal)

        modems = [m for m in command.get("modems") or [] if isinstance(m, dict)]
        if computer is not None:
            # Свой модем — в блоке выше, остальные станции обучающегося на этом компьютере не нужны.
            modems = [modem for modem in modems if not modem.get("is_yours")]
        modems.sort(key=lambda modem: not modem.get("is_yours"))  # свой модем первым
        lines = []
        for modem in modems:
            if modem.get("is_yours"):
                lines.append(f"<b>Ваш модем</b> {_modem_line(modem)}")
            else:
                partner = escape(str(modem.get("student_name") or "напарник"))
                lines.append(f"<b>Напарник</b> {partner}: {_modem_line(modem)}")
        if lines:
            box = self._block("taskModems", "МОДЕМЫ")
            box.layout().addWidget(self._label("<br>".join(lines), rich=True))
            note = self._label("Настраивайте модем по этому адресу, не по 192.168.222.222.")
            note.setObjectName("subtitle")
            box.layout().addWidget(note)
            self.body.addWidget(box)

        self._add_materials(command.get("materials"))

        sections = [s for s in (task or {}).get("sections") or [] if isinstance(s, dict)]
        for index, section in enumerate(sections, start=1):
            self._add_section(section, index, len(sections))
        self.body.addStretch()

    def _add_materials(self, raw: object) -> None:
        """Методички, которые преподаватель привязал к этому РМ: открыть одной кнопкой."""
        self._material_buttons = []
        materials = []
        for item in raw if isinstance(raw, list) else []:
            try:
                materials.append(Material.from_json(item))
            except (KeyError, TypeError, ValueError):
                continue
        if not materials:
            return
        box = self._block("taskMaterials", "МЕТОДИЧКА ПО РАБОЧЕМУ МЕСТУ")
        for material in materials:
            row = QHBoxLayout()
            row.setSpacing(10)
            text = QVBoxLayout()
            text.setSpacing(0)
            text.addWidget(self._label(material.title, "materialName"))
            meta = f"{material.filename} · {format_file_size(material.size_bytes)}"
            if material.description:
                meta = f"{material.description} · {meta}"
            text.addWidget(self._label(meta, "materialMeta"))
            row.addLayout(text, 1)
            button = QPushButton("Открыть", objectName="secondary")
            button.setEnabled(not self._material_busy)
            button.clicked.connect(lambda _=False, m=material: self.material_requested.emit(m))
            self._material_buttons.append(button)
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            box.layout().addLayout(row)
        self.body.addWidget(box)

    def set_material_busy(self, busy: bool) -> None:
        """Пока файл скачивается, новые не запускаем."""
        self._material_busy = busy
        for button in self._material_buttons:
            button.setEnabled(not busy)

    def _block(self, name: str, eyebrow: str) -> QFrame:
        """Цветная плашка с подписью сверху: цель, список модемов."""
        frame = QFrame(objectName=name)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(4)
        layout.addWidget(QLabel(eyebrow, objectName="taskBlockEyebrow"))
        return frame

    def _add_section(self, section: dict, index: int, total: int) -> None:
        card = QFrame(objectName="taskSection")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 12)
        layout.setSpacing(10)

        head = QFrame(objectName="taskSectionHead")
        head_layout = QVBoxLayout(head)
        head_layout.setContentsMargins(14, 10, 14, 10)
        head_layout.setSpacing(2)
        if total > 1:
            head_layout.addWidget(QLabel(f"Часть {index} из {total}", objectName="taskSectionMeta"))
        head_layout.addWidget(self._label(str(section.get("title", "")), "taskSectionTitle"))
        layout.addWidget(head)

        inner = QVBoxLayout()
        inner.setContentsMargins(14, 0, 14, 0)
        inner.setSpacing(8)
        params = [p for p in section.get("params") or [] if isinstance(p, dict)]
        if params:
            inner.addWidget(QLabel("ЗНАЧЕНИЯ", objectName="taskSubhead"))
            inner.addWidget(self._params_table(params))
        steps = [str(step) for step in section.get("steps") or []]
        if steps:
            inner.addWidget(QLabel(f"ШАГИ · {len(steps)}", objectName="taskSubhead"))
            for number, step in enumerate(steps, start=1):
                inner.addWidget(self._step_card(number, step))
        layout.addLayout(inner)
        self.body.addWidget(card)

    def _params_table(self, params: list[dict]) -> QFrame:
        box = QFrame(objectName="taskParams")
        grid = QGridLayout(box)
        grid.setContentsMargins(12, 8, 12, 8)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(5)
        row = 0
        for position, param in enumerate(params):
            if position:
                grid.addWidget(QFrame(objectName="paramDivider"), row, 0, 1, 2)
                row += 1
            name = self._label(str(param.get("name", "")), "paramName")
            name.setWordWrap(False)  # названия короткие: столбец по самому длинному
            grid.addWidget(name, row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(self._label(str(param.get("value", "")), "paramValue"), row, 1)
            row += 1
        grid.setColumnStretch(1, 1)
        return box

    def _step_card(self, number: int, step: str) -> QFrame:
        """Шаг задания: первая строка — что открыть, дальше — по действию на строку."""
        head, *actions = step.split("\n")
        card = QFrame(objectName="taskStep")
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 10, 12, 10)
        row.setSpacing(10)
        badge = QLabel(str(number), objectName="stepNumber")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(self._label(head, "stepHead"))
        for action in actions:
            if not action.strip():
                continue
            line = QHBoxLayout()
            line.setSpacing(6)
            line.addWidget(QLabel("›", objectName="stepBullet"), 0, Qt.AlignmentFlag.AlignTop)
            line.addWidget(self._label(action, "stepAction"), 1)
            text.addLayout(line)
        row.addLayout(text, 1)
        return card
