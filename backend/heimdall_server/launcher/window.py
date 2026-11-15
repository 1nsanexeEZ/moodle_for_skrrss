import os
import sys

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from heimdall_server import RELEASE_DATE, __version__
from heimdall_server.config import Settings
from heimdall_server.launcher.branding import AUTHORS_LINE, logo_icon, logo_pixmap
from heimdall_server.launcher.runtime import RuntimeCallbacks, ServerRuntime
from heimdall_server.netinfo import lan_addresses

STYLE = """
QWidget { font-family: "Segoe UI"; }
#root {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0d4a52, stop:0.45 #122a4f, stop:1 #2a1858);
}
QLabel { color: white; background: transparent; }
#title { font-size: 22px; font-weight: 700; }
#subtitle, #muted { color: rgba(255, 255, 255, 0.66); }
#muted { font-size: 12px; }
#footer { color: rgba(255, 255, 255, 0.55); font-size: 11px; }
#statusPill {
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 14px;
}
#statusText { font-size: 13px; font-weight: 600; }
#card {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 18px;
}
#cardLabel {
    color: rgba(255, 255, 255, 0.6);
    font-size: 11px; font-weight: 700; letter-spacing: 1px;
}
#address {
    font-family: "Consolas";
    font-size: 26px; font-weight: 700;
}
#error { color: #fecaca; font-size: 12px; }
QPushButton {
    border-radius: 12px; padding: 0 18px; min-height: 44px;
    font-size: 14px; font-weight: 600;
}
#primary { background: white; color: #0b5e66; border: none; }
#primary:hover { background: #e6fbf8; }
#primary:disabled { background: rgba(255, 255, 255, 0.35); color: rgba(11, 94, 102, 0.6); }
#secondary {
    background: transparent; color: white;
    border: 1px solid rgba(255, 255, 255, 0.28);
}
#secondary:hover { background: rgba(255, 255, 255, 0.08); }
#copy {
    min-height: 32px; padding: 0 12px; border-radius: 10px; font-size: 12px;
    background: rgba(255, 255, 255, 0.14); color: white; border: none;
}
#copy:hover { background: rgba(255, 255, 255, 0.22); }
#copy:disabled { background: rgba(255, 255, 255, 0.06); color: rgba(255, 255, 255, 0.35); }
QProgressBar {
    background: rgba(255, 255, 255, 0.12); border: none; border-radius: 2px; max-height: 4px;
}
QProgressBar::chunk { background: #7af0de; border-radius: 2px; }
"""

STATUS_COLORS = {
    "starting": "#fbbf24",
    "running": "#4ade80",
    "error": "#f87171",
    "stopped": "#9ca3af",
}


class RuntimeBridge(QObject):
    """Колбэки сервера приходят из фонового потока — передаём их в поток Qt сигналами."""

    status = Signal(str)
    started = Signal(int)
    error = Signal(str)
    stopped = Signal()

    def callbacks(self) -> RuntimeCallbacks:
        return RuntimeCallbacks(
            on_status=self.status.emit,
            on_started=self.started.emit,
            on_error=self.error.emit,
            on_stopped=self.stopped.emit,
        )


class LauncherWindow(QWidget):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.port: int | None = None
        self._browser_opened = False
        self._quitting = False
        self._tray_hint_shown = False
        self.tray: QSystemTrayIcon | None = None

        self.bridge = RuntimeBridge()
        self.runtime = ServerRuntime(settings, self.bridge.callbacks(), require_web=True)
        self.bridge.status.connect(self._on_status)
        self.bridge.started.connect(self._on_started)
        self.bridge.error.connect(self._on_error)
        self.bridge.stopped.connect(self._on_stopped)

        font = QFont()
        font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter"])
        font.setPointSize(10)
        self.setFont(font)
        self.setWindowTitle("Heimdall Server")
        self.setWindowIcon(logo_icon())
        self.setFixedSize(460, 600)
        self._build_ui()
        self._build_tray()

    # --- интерфейс ---

    def _build_ui(self) -> None:
        self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        root = QFrame(objectName="root")
        outer.addWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(32, 32, 32, 24)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setSpacing(14)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(56, self.devicePixelRatioF()))
        header.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(QLabel("Heimdall Server", objectName="title"))
        titles.addWidget(
            QLabel("Сервер платформы для занятий по радиосвязи", objectName="subtitle")
        )
        header.addLayout(titles)
        header.addStretch()
        layout.addLayout(header)
        layout.addSpacing(28)

        pill = QFrame(objectName="statusPill")
        pill_layout = QHBoxLayout(pill)
        pill_layout.setContentsMargins(14, 6, 16, 6)
        pill_layout.setSpacing(8)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(10, 10)
        self.status_text = QLabel("Подготовка…", objectName="statusText")
        pill_layout.addWidget(self.status_dot)
        pill_layout.addWidget(self.status_text)
        status_row = QHBoxLayout()
        status_row.addWidget(pill)
        status_row.addStretch()
        layout.addLayout(status_row)
        layout.addSpacing(12)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        layout.addSpacing(16)

        card = QFrame(objectName="card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(8)
        card_layout.addWidget(QLabel("АДРЕС ДЛЯ СТУДЕНТОВ", objectName="cardLabel"))
        address_row = QHBoxLayout()
        self.address = QLabel("—", objectName="address")
        self.address.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.copy_button = QPushButton("Копировать", objectName="copy")
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.clicked.connect(self._copy_address)
        self.copy_button.setEnabled(False)
        address_row.addWidget(self.address)
        address_row.addStretch()
        address_row.addWidget(self.copy_button)
        card_layout.addLayout(address_row)
        self.hint = QLabel(
            "Приложение студента найдёт сервер само. Адрес пригодится, "
            "только если автопоиск не сработал.",
            objectName="muted",
        )
        self.hint.setWordWrap(True)
        card_layout.addWidget(self.hint)
        self.error_text = QLabel(objectName="error")
        self.error_text.setWordWrap(True)
        self.error_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.error_text.hide()
        card_layout.addWidget(self.error_text)
        layout.addWidget(card)

        layout.addStretch()

        self.open_button = QPushButton("Открыть кабинет преподавателя", objectName="primary")
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self._on_primary)
        self.open_button.setEnabled(False)
        layout.addWidget(self.open_button)
        layout.addSpacing(10)
        self.quit_button = QPushButton("Остановить сервер и выйти", objectName="secondary")
        self.quit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quit_button.clicked.connect(self.request_quit)
        layout.addWidget(self.quit_button)
        layout.addSpacing(22)

        footer = QLabel(
            f"Heimdall {__version__} от {RELEASE_DATE} · Разработано: {AUTHORS_LINE}",
            objectName="footer",
        )
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setWordWrap(True)
        layout.addWidget(footer)

        self._set_state("starting", "Подготовка…")

    def _build_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(logo_icon(), self)
        self.tray.setToolTip("Heimdall Server")
        menu = QMenu()
        menu.addAction("Открыть кабинет", self.open_cabinet)
        menu.addAction("Показать окно", self.bring_to_front)
        menu.addSeparator()
        menu.addAction("Остановить сервер и выйти", self.request_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: (
                self.bring_to_front()
                if reason == QSystemTrayIcon.ActivationReason.Trigger
                else None
            )
        )
        self.tray.show()
        self._tray_menu = menu

    def _set_state(self, state: str, text: str) -> None:
        self.status_dot.setStyleSheet(f"background: {STATUS_COLORS[state]}; border-radius: 5px;")
        self.status_text.setText(text)
        self.progress.setVisible(state == "starting")
        if self.tray is not None:
            self.tray.setToolTip(f"Heimdall Server — {text}")

    # --- события сервера ---

    def start_server(self) -> None:
        self.error_text.hide()
        self.hint.show()
        self.open_button.setText("Открыть кабинет преподавателя")
        self.open_button.setEnabled(False)
        self._set_state("starting", "Подготовка…")
        self.runtime.start()

    def _on_status(self, text: str) -> None:
        self._set_state("starting", text)

    def _on_started(self, port: int) -> None:
        self.port = port
        addresses = lan_addresses()
        host = addresses[0] if addresses else "127.0.0.1"
        self.address.setText(f"{host}:{port}")
        if len(addresses) > 1:
            self.address.setToolTip(
                "Другие сети этого компьютера:\n" + "\n".join(f"{a}:{port}" for a in addresses[1:])
            )
        self.copy_button.setEnabled(True)
        self.open_button.setEnabled(True)
        self._set_state("running", "Сервер работает")
        if not self._browser_opened and not os.environ.get("HEIMDALL_NO_BROWSER"):
            self._browser_opened = True
            self.open_cabinet()

    def _on_error(self, message: str) -> None:
        self._set_state("error", "Не удалось запустить сервер")
        self.port = None
        self.address.setText("—")
        self.copy_button.setEnabled(False)
        self.hint.hide()
        log_dir = self.settings.data_dir / "logs"
        self.error_text.setText(f"{message}\n\nПодробности в журнале: {log_dir}")
        self.error_text.show()
        self.open_button.setText("Повторить запуск")
        self.open_button.setEnabled(True)
        self.runtime.stop()

    def _on_stopped(self) -> None:
        if self._quitting:
            QApplication.quit()
        else:
            self._set_state("stopped", "Сервер остановлен")

    # --- действия ---

    def _on_primary(self) -> None:
        if self.error_text.isVisible():
            self.start_server()
        else:
            self.open_cabinet()

    def open_cabinet(self) -> None:
        if self.port is not None:
            QDesktopServices.openUrl(QUrl(f"http://localhost:{self.port}"))

    def _copy_address(self) -> None:
        QGuiApplication.clipboard().setText(self.address.text())
        self.copy_button.setText("Скопировано")
        QTimer.singleShot(1500, lambda: self.copy_button.setText("Копировать"))

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def request_quit(self) -> None:
        if self.runtime.running:
            answer = QMessageBox.question(
                self,
                "Остановить сервер?",
                "Студенты потеряют связь с сервером, а кабинет перестанет открываться.\n\n"
                "Остановить Heimdall Server?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._quitting = True
        self.quit_button.setEnabled(False)
        self.open_button.setEnabled(False)
        self._set_state("starting", "Остановка…")
        if self.runtime.running:
            # stop() блокирует до остановки PostgreSQL — выполняем после отрисовки статуса
            QTimer.singleShot(50, self._stop_and_quit)
        else:
            QTimer.singleShot(0, QApplication.quit)

    def _stop_and_quit(self) -> None:
        self.runtime.stop()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._quitting:
            return
        if not self.runtime.running:
            QApplication.quit()
            return
        event.ignore()
        if self.tray is None:
            self.request_quit()
            return
        # Крестик сворачивает в трей: случайно закрыть сервер посреди теста было бы обидно
        self.hide()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.showMessage(
                "Heimdall Server работает",
                "Сервер продолжает работать в фоне. Иконка — в области уведомлений.",
                logo_icon(),
                4000,
            )


def platform_setup() -> None:
    """Отдельная иконка на панели задач Windows (а не значок python.exe)."""
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Heimdall.Server")
        except Exception:
            pass
