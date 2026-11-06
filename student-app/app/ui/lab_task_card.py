from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

ROLE_TITLES = {
    "hub": "центр, DAMA hub",
    "station": "станция, DAMA station",
    "rm2_hub": "центр, DAMA hub",
    "rm2_inroute": "inroute, DAMA inroute",
    "rm2_station1": "станция № 1, DAMA station",
    "rm2_station2": "станция № 2, DAMA station",
}

PROGRESS_STYLE = """
QProgressBar { background: #e8edf3; border: none; border-radius: 4px; max-height: 8px; }
QProgressBar::chunk { background: #138d85; border-radius: 4px; }
"""


def _modem_line(modem: dict) -> str:
    """«Стол 1» (станция, DAMA station) — http://… со ссылкой, которую можно открыть."""
    role = ROLE_TITLES.get(modem.get("role") or "")
    text = f"«{escape(str(modem.get('title', 'модем')))}»" + (f" ({role})" if role else "")
    url = modem.get("web_url")
    if url:
        text += f' — <a href="{escape(url)}">{escape(url)}</a>'
    return text


def _step_item(step: str) -> str:
    """Шаг задания: первая строка — что открыть (жирным), дальше — по действию на строку."""
    head, *actions = step.split("\n")
    lines = [f"<b>{escape(head)}</b>", *(f"– {escape(action)}" for action in actions)]
    return f"<li style='margin-bottom:10px'>{'<br>'.join(lines)}</li>"


class LabTaskCard(QFrame):
    """Задание лабораторной с модемами: свой модем и напарник, что настроить и процент пары.

    Задание присылает сервер (`configure_modem`); карточка видна, пока идёт лабораторная.
    """

    def __init__(self) -> None:
        super().__init__(objectName="gradeCard")
        self._content = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_box.addWidget(QLabel("ЛАБОРАТОРНАЯ", objectName="eyebrow"))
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

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget(objectName="labTaskBody")
        body.setStyleSheet("QWidget#labTaskBody, QWidget#labTaskParams { background: #ffffff; }")
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(0, 4, 6, 0)
        self.body.setSpacing(10)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

    def show_task(self, command: dict) -> None:
        self.title.setText(str(command.get("lab_title", "")))
        pair = int(command.get("progress_percent") or 0)
        mine = command.get("my_progress_percent")
        mine = pair if mine is None else int(mine)
        self.percent.setText(f"Вы: {mine} %")
        self.pair_percent.setText(f"пара: {pair} %")
        self.progress.setValue(mine)
        if command.get("pair_status") == "completed":
            self.stage.setText(
                "Пара выполнила задание. Можно показать результат преподавателю."
            )
        elif stage := command.get("stage_title"):
            self.stage.setText(f"Следующий этап: {stage}")
        else:
            self.stage.setText("Сервер ещё не проверил модемы пары.")
        # Задание за лабораторную не меняется: пересобираем текст, только если оно другое, —
        # иначе каждые 10 секунд сбрасывалась бы прокрутка.
        content = repr((command.get("task"), command.get("modems")))
        if content != self._content:
            self._content = content
            self._fill_body(command)

    def _clear(self) -> None:
        while self.body.count():
            item = self.body.takeAt(0)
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

    def _fill_body(self, command: dict) -> None:
        self._clear()
        task = command.get("task") if isinstance(command.get("task"), dict) else None
        if task and task.get("goal"):
            self.body.addWidget(self._label(str(task["goal"])))

        modems = [m for m in command.get("modems") or [] if isinstance(m, dict)]
        modems.sort(key=lambda modem: not modem.get("is_yours"))  # свой модем первым
        lines = []
        for modem in modems:
            if modem.get("is_yours"):
                lines.append(f"<b>Ваш модем</b> {_modem_line(modem)}")
            else:
                partner = escape(str(modem.get("student_name") or "напарник"))
                lines.append(f"<b>Напарник</b> {partner}: {_modem_line(modem)}")
        if lines:
            lines.append("Настраивайте модем по этому адресу, не по 192.168.222.222.")
            self.body.addWidget(self._label("<br>".join(lines), "subtitle", rich=True))

        for section in (task or {}).get("sections") or []:
            if isinstance(section, dict):
                self._add_section(section)
        self.body.addStretch()

    def _add_section(self, section: dict) -> None:
        self.body.addWidget(self._label(str(section.get("title", "")), "sectionTitle"))
        params = [p for p in section.get("params") or [] if isinstance(p, dict)]
        if params:
            grid_box = QWidget(objectName="labTaskParams")
            grid = QGridLayout(grid_box)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(3)
            for row, param in enumerate(params):
                name = self._label(str(param.get("name", "")), "subtitle")
                name.setWordWrap(False)  # названия короткие: столбец по самому длинному
                grid.addWidget(name, row, 0)
                value = self._label(f"<b>{escape(str(param.get('value', '')))}</b>", rich=True)
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                grid.addWidget(value, row, 1)
            grid.setColumnStretch(1, 1)
            self.body.addWidget(grid_box)
        steps = [str(step) for step in section.get("steps") or []]
        if steps:
            items = "".join(_step_item(step) for step in steps)
            self.body.addWidget(
                self._label(f"<ol style='margin-left:-20px'>{items}</ol>", rich=True)
            )
