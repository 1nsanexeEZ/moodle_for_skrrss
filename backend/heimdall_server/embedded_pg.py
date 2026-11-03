"""Встроенный PostgreSQL: собственный кластер в папке данных, доступный только с localhost.

Преподавателю не нужно ничего настраивать: при первом запуске выполняется initdb,
пароль генерируется и сохраняется рядом с кластером.
"""

import asyncio
import json
import logging
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import asyncpg

logger = logging.getLogger(__name__)

DB_USER = "heimdall"
DB_NAME = "heimdall"

_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
_EXE = ".exe" if sys.platform == "win32" else ""
# pg_ctl пишет сообщения в кодировке консоли
_OUTPUT_ENCODING = "oem" if sys.platform == "win32" else "utf-8"
_PORT_SCAN_RANGE = 100


class EmbeddedPostgresError(RuntimeError):
    pass


def install_bundled_pg() -> Path | None:
    """PostgreSQL внутри exe одним файлом (pgsql.zip): распаковывает его в %LOCALAPPDATA%.

    PyInstaller распаковывает программу во временную папку и удаляет её после выхода, а сервер
    базы должен работать из постоянной: копия обновляется, только если сменилась версия сборки.
    Архивом, а не папкой — иначе PyInstaller разбирает DLL PostgreSQL и кладёт их копии рядом.
    """
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle is None or not (archive := Path(bundle) / "pgsql.zip").is_file():
        return None
    target = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Heimdall" / "pgsql"
    with zipfile.ZipFile(archive) as bundled:
        version = bundled.read("VERSION").decode("utf-8")
        marker = target / "VERSION"
        if not marker.is_file() or marker.read_text(encoding="utf-8") != version:
            shutil.rmtree(target, ignore_errors=True)
            try:
                bundled.extractall(target)
            except OSError:
                # Старый сервер базы ещё работает из этой папки и держит файлы: берём их как есть.
                logger.exception("Не удалось обновить PostgreSQL в %s", target)
    return target / "bin"


def find_pg_bin_dir(explicit: Path | None = None) -> Path:
    """Ищет папку с initdb/pg_ctl: явный путь → рядом с программой → Program Files → PATH."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if env := os.environ.get("HEIMDALL_PG_BIN_DIR"):
        candidates.append(Path(env))
    if getattr(sys, "frozen", False):
        if (installed := install_bundled_pg()) is not None:
            candidates.append(installed)
        candidates.append(Path(sys.executable).parent / "pgsql" / "bin")
    if sys.platform == "win32":
        root = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL"
        if root.is_dir():
            versions = sorted(
                (p for p in root.iterdir() if p.name.split(".")[0].isdigit()),
                key=lambda p: int(p.name.split(".")[0]),
                reverse=True,
            )
            candidates.extend(v / "bin" for v in versions)
    if found := shutil.which("pg_ctl"):
        candidates.append(Path(found).parent)

    for candidate in candidates:
        if (candidate / f"pg_ctl{_EXE}").is_file() and (candidate / f"initdb{_EXE}").is_file():
            return candidate
    raise EmbeddedPostgresError(
        "Не найдены бинарники PostgreSQL (initdb, pg_ctl). "
        "Установите PostgreSQL или укажите папку в HEIMDALL_PG_BIN_DIR."
    )


def _run_sync[T](coro: Coroutine[object, object, T]) -> T:
    """asyncio.run, который работает и при уже запущенном event loop (в отдельном потоке)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()


def _port_is_free(port: int) -> bool:
    # Windows резервирует диапазоны портов (Hyper-V/WSL) — bind на них даёт отказ в доступе.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


@dataclass
class _Credentials:
    password: str
    port: int | None
    # Кластеры, созданные до переименования в Heimdall, используют пользователя и БД «easy2».
    user: str = DB_USER
    database: str = DB_NAME


class EmbeddedPostgres:
    def __init__(self, data_dir: Path, port: int, bin_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.preferred_port = port
        self.bin_dir = find_pg_bin_dir(bin_dir)
        self._credentials_file = self.data_dir.parent / "postgres.json"
        self._log_file = self.data_dir.parent / "postgres.log"

    @property
    def port(self) -> int:
        """Порт, на котором кластер запускался последний раз (сохраняется в postgres.json)."""
        if self._credentials_file.is_file():
            return self._load_credentials().port or self.preferred_port
        return self.preferred_port

    # --- публичный интерфейс ---

    @property
    def url(self) -> str:
        c = self._load_credentials()
        # База слушает только 127.0.0.1: SSL не нужен, а в собранной программе попытка его
        # согласовать падает на системных сертификатах (ssl.SSLError: system lib).
        return (
            f"postgresql+asyncpg://{c.user}:{c.password}@127.0.0.1:{self.port}/{c.database}"
            "?ssl=disable"
        )

    def is_initialized(self) -> bool:
        return (self.data_dir / "PG_VERSION").is_file() and self._credentials_file.is_file()

    def is_running(self) -> bool:
        if not (self.data_dir / "PG_VERSION").is_file():
            return False
        result = self._run("pg_ctl", "status", "-D", str(self.data_dir), check=False)
        return result.returncode == 0

    def start(self) -> str:
        """Инициализирует кластер при необходимости, запускает его и создаёт БД. Возвращает URL."""
        if not self.is_initialized():
            self._init_cluster()
        if not self.is_running():
            self._start_server()
        _run_sync(self._ensure_database())
        return self.url

    def stop(self) -> None:
        if self.is_running():
            self._run("pg_ctl", "stop", "-D", str(self.data_dir), "-m", "fast", "-w")

    # --- внутреннее ---

    def _bin(self, name: str) -> str:
        return str(self.bin_dir / f"{name}{_EXE}")

    def _run(self, name: str, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        # Вывод пишем во временный файл, а не в PIPE: postgres наследует дескрипторы,
        # и pipe никогда бы не закрылся.
        env = {**os.environ, "LC_MESSAGES": "C"}
        with tempfile.TemporaryFile(mode="w+", encoding=_OUTPUT_ENCODING, errors="replace") as out:
            result = subprocess.run(
                [self._bin(name), *args],
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                creationflags=_NO_WINDOW,
            )
            out.seek(0)
            output = out.read()
        if check and result.returncode != 0:
            raise EmbeddedPostgresError(f"{name} завершился с кодом {result.returncode}:\n{output}")
        return subprocess.CompletedProcess(result.args, result.returncode, output, "")

    def _load_credentials(self) -> _Credentials:
        data = json.loads(self._credentials_file.read_text(encoding="utf-8"))
        return _Credentials(
            password=data["password"],
            port=data.get("port"),
            user=data.get("user", DB_USER),
            database=data.get("database", DB_NAME),
        )

    def _save_credentials(self, credentials: _Credentials) -> None:
        data = {
            "user": credentials.user,
            "password": credentials.password,
            "database": credentials.database,
            "port": credentials.port,
        }
        self._credentials_file.write_text(json.dumps(data), encoding="utf-8")

    def _pick_port(self) -> int:
        start = self.port
        for port in range(start, start + _PORT_SCAN_RANGE):
            if _port_is_free(port):
                return port
        raise EmbeddedPostgresError(
            f"Не удалось найти свободный порт для PostgreSQL в диапазоне {start}–"
            f"{start + _PORT_SCAN_RANGE - 1}. Укажите другой в HEIMDALL_PG_PORT."
        )

    def _init_cluster(self) -> None:
        if self.data_dir.exists() and any(self.data_dir.iterdir()):
            raise EmbeddedPostgresError(
                f"Папка {self.data_dir} не пуста, но кластер не инициализирован полностью. "
                "Удалите её вручную, если данные не нужны."
            )
        self.data_dir.mkdir(parents=True, exist_ok=True)
        password = secrets.token_hex(24)

        pwfile = self.data_dir.parent / ".pwfile"
        pwfile.write_text(password, encoding="utf-8")
        try:
            base_args = ["-D", str(self.data_dir), "-U", DB_USER, f"--pwfile={pwfile}"]
            base_args += ["-A", "scram-sha-256", "-E", "UTF8"]
            # ICU с русской локалью даёт правильную сортировку ФИО; если ICU недоступен — C.
            try:
                self._run(
                    "initdb",
                    *base_args,
                    "--locale=C",
                    "--locale-provider=icu",
                    "--icu-locale=ru-RU",
                )
            except EmbeddedPostgresError:
                shutil.rmtree(self.data_dir, ignore_errors=True)
                self.data_dir.mkdir(parents=True, exist_ok=True)
                self._run("initdb", *base_args, "--locale=C")
        finally:
            pwfile.unlink(missing_ok=True)

        self._save_credentials(_Credentials(password=password, port=None))

    def _start_server(self) -> None:
        port = self._pick_port()
        if port != self.port or self._load_credentials().port is None:
            credentials = self._load_credentials()
            credentials.port = port
            self._save_credentials(credentials)
        options = f"-p {port} -c listen_addresses=127.0.0.1"
        try:
            self._run(
                "pg_ctl",
                "start",
                "-D",
                str(self.data_dir),
                "-l",
                str(self._log_file),
                "-w",
                "-t",
                "60",
                "-o",
                options,
            )
        except EmbeddedPostgresError as exc:
            log_tail = ""
            if self._log_file.is_file():
                log_tail = "\n".join(
                    self._log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
                )
            raise EmbeddedPostgresError(f"{exc}\nЖурнал PostgreSQL:\n{log_tail}") from exc

    async def _ensure_database(self) -> None:
        c = self._load_credentials()
        conn = await asyncpg.connect(
            host="127.0.0.1",
            port=self.port,
            user=c.user,
            password=c.password,
            database="postgres",
            ssl=False,
        )
        try:
            exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", c.database)
            if not exists:
                await conn.execute(f'CREATE DATABASE "{c.database}"')
        finally:
            await conn.close()
