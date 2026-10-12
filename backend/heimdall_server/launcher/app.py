"""Heimdall Server — программа преподавателя.

Запускает встроенный PostgreSQL и сервер, открывает кабинет в браузере и показывает
адрес для студентов. Повторный запуск не создаёт второй сервер, а показывает окно первого.
"""

import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from heimdall_server.config import Settings, get_settings
from heimdall_server.launcher.branding import logo_icon
from heimdall_server.launcher.window import LauncherWindow, platform_setup

INSTANCE_NAME = "heimdall-server-launcher"


def setup_logging(settings: Settings) -> None:
    log_dir = settings.data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / "server.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def _notify_running_instance() -> bool:
    """Если лаунчер уже запущен — просим его показать окно."""
    socket = QLocalSocket()
    socket.connectToServer(INSTANCE_NAME)
    if not socket.waitForConnected(300):
        return False
    socket.write(b"show")
    socket.flush()
    socket.waitForBytesWritten(300)
    socket.disconnectFromServer()
    return True


def main() -> int:
    platform_setup()
    app = QApplication(sys.argv)
    app.setApplicationName("Heimdall Server")
    app.setWindowIcon(logo_icon())
    app.setQuitOnLastWindowClosed(False)

    if _notify_running_instance():
        return 0

    settings = get_settings()
    setup_logging(settings)
    logging.getLogger(__name__).info("Запуск Heimdall Server")

    window = LauncherWindow(settings)

    instance_server = QLocalServer()
    QLocalServer.removeServer(INSTANCE_NAME)
    instance_server.listen(INSTANCE_NAME)
    instance_server.newConnection.connect(window.bring_to_front)

    window.show()
    QTimer.singleShot(0, window.start_server)
    code = app.exec()
    window.runtime.stop()
    return code


if __name__ == "__main__":
    sys.exit(main())
