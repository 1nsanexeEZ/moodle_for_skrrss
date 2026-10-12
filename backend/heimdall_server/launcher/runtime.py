"""Жизненный цикл сервера в лаунчере: встроенный PostgreSQL → миграции → uvicorn.

Модуль не зависит от Qt: окно лишь подписывается на колбэки и вызывает start/stop.
"""

import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import uvicorn

from heimdall_server.config import REPO_DIR, Settings
from heimdall_server.embedded_pg import EmbeddedPostgres
from heimdall_server.main import create_app
from heimdall_server.migrate import run_migrations

logger = logging.getLogger(__name__)

_PORT_ATTEMPTS = 20


def port_is_free(port: int, host: str = "0.0.0.0") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def pick_port(preferred: int) -> int:
    for port in range(preferred, preferred + _PORT_ATTEMPTS):
        if port_is_free(port):
            return port
    raise RuntimeError(
        f"Порты {preferred}–{preferred + _PORT_ATTEMPTS - 1} заняты другими программами"
    )


@dataclass
class RuntimeCallbacks:
    on_status: Callable[[str], None]
    on_started: Callable[[int], None]
    on_error: Callable[[str], None]
    on_stopped: Callable[[], None]


class ServerRuntime:
    def __init__(
        self, settings: Settings, callbacks: RuntimeCallbacks, *, require_web: bool = False
    ) -> None:
        self.settings = settings
        self.callbacks = callbacks
        self.require_web = require_web
        self.port: int | None = None
        self._pg: EmbeddedPostgres | None = None
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._thread = threading.Thread(target=self._run, name="heimdall-server", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 15) -> None:
        """Останавливает API и встроенный PostgreSQL. Блокирует до завершения."""
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout)
        self._thread = None
        self._server = None
        if self._pg is not None:
            try:
                self._pg.stop()
            except Exception:
                logger.exception("Не удалось остановить PostgreSQL")
            self._pg = None

    # --- поток сервера ---

    def _run(self) -> None:
        try:
            if self.require_web:
                self._ensure_frontend()
            url = self._prepare_database()
            self.callbacks.on_status("Запуск сервера…")
            self.port = pick_port(self.settings.port)
            settings = self.settings.model_copy(update={"port": self.port})
            app = create_app(settings, database_url=url)
            config = uvicorn.Config(
                app,
                host=settings.host,
                port=self.port,
                log_config=None,
                access_log=False,
            )
            self._server = uvicorn.Server(config)
            threading.Thread(target=self._watch_started, daemon=True).start()
            self._server.run()
            if not self._server.started:
                raise RuntimeError(f"Не удалось запустить сервер на порту {self.port}")
        except Exception as exc:
            logger.exception("Ошибка запуска сервера")
            self.callbacks.on_error(str(exc) or exc.__class__.__name__)
            return
        self.callbacks.on_stopped()

    def _ensure_frontend(self) -> None:
        if (self.settings.web_dir / "index.html").is_file():
            return

        if getattr(sys, "frozen", False):
            raise RuntimeError(
                f"Не найдена сборка кабинета преподавателя: {self.settings.web_dir}. "
                "Переустановите Heimdall Server вместе с папкой web."
            )

        frontend_dir = REPO_DIR / "teacher-web"
        dist_dir = frontend_dir / "dist"
        if self.settings.web_dir.resolve() != dist_dir.resolve():
            raise RuntimeError(f"Не найдена сборка кабинета преподавателя: {self.settings.web_dir}")
        if not (frontend_dir / "package.json").is_file():
            raise RuntimeError(f"Не найдена папка исходников кабинета: {frontend_dir}")
        if shutil.which("npm") is None:
            raise RuntimeError(
                "Для первой сборки кабинета не найден npm. Установите Node.js 22+ "
                "и запустите Heimdall Server повторно."
            )

        self.callbacks.on_status("Сборка кабинета преподавателя…")
        try:
            result = subprocess.run(
                [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", "npm run build"],
                cwd=frontend_dir,
                capture_output=True,
                check=False,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Сборка кабинета преподавателя превысила 5 минут") from exc

        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip()
            if details:
                logger.error("Сборка кабинета завершилась ошибкой:\n%s", details)
            summary = details[-2000:] if details else "npm run build завершилась с ошибкой"
            raise RuntimeError(f"Не удалось собрать кабинет преподавателя:\n{summary}")
        if not (dist_dir / "index.html").is_file():
            raise RuntimeError("Сборка кабинета завершилась без файла teacher-web/dist/index.html")

    def _prepare_database(self) -> str:
        if self.settings.database_url:
            url = self.settings.database_url
        else:
            self.callbacks.on_status("Запуск базы данных…")
            self._pg = EmbeddedPostgres(
                self.settings.pg_data_dir, self.settings.pg_port, self.settings.pg_bin_dir
            )
            url = self._pg.start()
        self.callbacks.on_status("Обновление базы данных…")
        run_migrations(url)
        return url

    def _watch_started(self) -> None:
        while self._server is not None and not self._server.should_exit:
            if self._server.started:
                assert self.port is not None
                self.callbacks.on_started(self.port)
                return
            time.sleep(0.1)
