import os
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


def default_data_dir() -> Path:
    """Собранная программа хранит данные в %APPDATA%\\Heimdall, при разработке — в backend/.data."""
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("APPDATA") or Path.home()) / "Heimdall"
    return BACKEND_DIR / ".data"


def bundle_dir() -> Path | None:
    """Папка с файлами собранной программы: у exe одним файлом — куда PyInstaller их распаковал."""
    if not getattr(sys, "frozen", False):
        return None
    return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))


def default_web_dir() -> Path:
    """Собранный веб-кабинет: внутри программы или teacher-web/dist в репозитории."""
    if (bundle := bundle_dir()) is not None:
        return bundle / "web"
    return REPO_DIR / "teacher-web" / "dist"


def default_port() -> int:
    """Собранная программа слушает порт 80 (его ждёт приложение студента), разработка — 8000."""
    return 80 if getattr(sys, "frozen", False) else 8000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="HEIMDALL_",
        env_file=BACKEND_DIR / ".env",
        extra="ignore",
    )

    data_dir: Path = Field(default_factory=default_data_dir)

    # Внешняя БД. Если не задана, поднимается встроенный PostgreSQL в data_dir.
    database_url: str | None = None
    pg_bin_dir: Path | None = None
    pg_port: int = 25432

    # Если папки нет (разработка через Vite), сервер отдаёт только API.
    web_dir: Path = Field(default_factory=default_web_dir)

    host: str = "0.0.0.0"
    port: int = Field(default_factory=default_port)
    # Порт, на который заходят студенты, если он отличается от port (сервер в Docker за пробросом
    # 80 → 8000): его сообщает автопоиск и показывает баннер.
    public_port: int | None = None

    # Ответ на UDP-запросы автопоиска от приложения студента (см. discovery.py)
    discovery_enabled: bool = True
    discovery_port: int = 41333

    # Опрос модемов UHP из справочника (см. services/modem_poller.py).
    uhp_poll_enabled: bool = True
    uhp_status_interval_s: float = 5.0
    uhp_config_interval_s: float = 15.0
    # Недоступный модем опрашиваем реже, чтобы не ждать таймаутов каждые 5 секунд: цикл опроса ждёт
    # самый медленный модем. Но и не слишком редко: кабель переподключают прямо на занятии, и модем
    # должен вернуться на монитор вскоре после этого.
    uhp_offline_interval_s: float = 10.0
    # Ожидание ответа на одну страницу. Таблицу профилей /cc3 живой модем отдаёт до ~5 с;
    # соединение ждём не дольше 3 с (uhp.client.CONNECT_TIMEOUT_S).
    uhp_timeout_s: float = 15.0

    session_ttl_days: int = 30
    cookie_secure: bool = False
    # Дополнительные Origin, с которых разрешены изменяющие запросы (например, Vite dev-сервер).
    trusted_origins: list[str] = []

    @property
    def pg_data_dir(self) -> Path:
        return self.data_dir / "pgdata"


@lru_cache
def get_settings() -> Settings:
    return Settings()
