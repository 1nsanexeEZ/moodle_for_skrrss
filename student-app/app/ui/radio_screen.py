from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.radio.agent import RadioAgent
from app.radio.station import MAX_FREQUENCY_KHZ, MIN_FREQUENCY_KHZ, MODES
from app.ui.styles import APP_STYLES


class RadioScreen(QWidget):
    """Экран эмулятора станции: питание, частота, режим и передача."""

    return_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet(APP_STYLES)
        self.setObjectName("radioRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._agent: RadioAgent | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 26, 34, 30)
        outer.setSpacing(18)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(1)
        heading.addWidget(QLabel("Радиостанция", objectName="pageTitle"))
        heading.addWidget(QLabel("Эмулятор станции · СКРС", objectName="subtitle"))
        header.addLayout(heading)
        header.addStretch()
        self.back_button = QPushButton("К заданиям")
        self.back_button.setObjectName("secondary")
        self.back_button.clicked.connect(self.return_requested.emit)
        header.addWidget(self.back_button)
        outer.addLayout(header)

        card = QFrame(objectName="formCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 18, 22, 18)
        card_layout.setSpacing(14)

        self.power_button = QPushButton("Питание выключено")
        self.power_button.setCheckable(True)
        self.power_button.toggled.connect(self._on_power_toggled)
        card_layout.addWidget(self.power_button)

        tuning = QHBoxLayout()
        tuning.addWidget(QLabel("Частота", objectName="fieldHint"))
        self.frequency_box = QSpinBox()
        self.frequency_box.setRange(MIN_FREQUENCY_KHZ, MAX_FREQUENCY_KHZ)
        self.frequency_box.setSuffix(" кГц")
        # Частота уходит на сервер при подтверждении, а не на каждый символ.
        self.frequency_box.setKeyboardTracking(False)
        self.frequency_box.valueChanged.connect(self._on_frequency_changed)
        tuning.addWidget(self.frequency_box, 1)
        tuning.addWidget(QLabel("Режим", objectName="fieldHint"))
        self.mode_box = QComboBox()
        self.mode_box.addItems(MODES)
        self.mode_box.currentTextChanged.connect(self._on_mode_changed)
        tuning.addWidget(self.mode_box)
        card_layout.addLayout(tuning)

        self.ptt_button = QPushButton("Удерживать для передачи")
        self.ptt_button.pressed.connect(self._on_ptt_pressed)
        self.ptt_button.released.connect(self._on_ptt_released)
        card_layout.addWidget(self.ptt_button)
        outer.addWidget(card)

        self.state_label = QLabel("", objectName="subtitle")
        self.state_label.setWordWrap(True)
        outer.addWidget(self.state_label)
        outer.addStretch()
        self.status_label = QLabel("", objectName="subtitle")
        self.status_label.setWordWrap(True)
        outer.addWidget(self.status_label)

    def attach(self, agent: RadioAgent) -> None:
        self._agent = agent
        agent.assignment_changed.connect(self.set_controls_enabled)
        agent.status_changed.connect(self.set_status)
        self._sync_from_station()
        self.set_controls_enabled(agent.has_assignment)

    def set_controls_enabled(self, enabled: bool) -> None:
        for control in (
            self.power_button,
            self.frequency_box,
            self.mode_box,
            self.ptt_button,
        ):
            control.setEnabled(enabled)
        if not enabled:
            self.state_label.setText("Станция не назначена: ожидайте задание преподавателя.")

    def set_status(self, text: str, is_error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #b54748;" if is_error else "")

    def _sync_from_station(self) -> None:
        if self._agent is None:
            return
        station = self._agent.station
        with (
            QSignalBlocker(self.power_button),
            QSignalBlocker(self.frequency_box),
            QSignalBlocker(self.mode_box),
        ):
            self.power_button.setChecked(station.powered)
            self.frequency_box.setValue(station.frequency_khz)
            self.mode_box.setCurrentText(station.mode)
        self._refresh_texts()

    def _refresh_texts(self) -> None:
        if self._agent is None:
            return
        station = self._agent.station
        self.power_button.setText("Питание включено" if station.powered else "Питание выключено")
        if not station.powered:
            mode_text = "станция выключена"
        else:
            mode_text = "передача" if station.ptt else "приём"
        self.state_label.setText(f"{station.frequency_khz} кГц · {station.mode} · {mode_text}")

    def _on_power_toggled(self, checked: bool) -> None:
        if self._agent is not None:
            self._agent.set_power(checked)
        self._sync_from_station()

    def _on_frequency_changed(self, value: int) -> None:
        if self._agent is not None:
            self._agent.tune(value)
        self._refresh_texts()

    def _on_mode_changed(self, mode: str) -> None:
        if self._agent is not None and mode:
            self._agent.set_mode(mode)
        self._refresh_texts()

    def _on_ptt_pressed(self) -> None:
        if self._agent is not None:
            self._agent.press_ptt()
        self._refresh_texts()

    def _on_ptt_released(self) -> None:
        if self._agent is not None:
            self._agent.release_ptt()
        self._refresh_texts()
