import os
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


def default_data_dir() -> Path:
    """Собранная программа хранит данные в %APPDATA%\\Easy2, при разработке — в backend/.data."""
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("APPDATA") or Path.home()) / "Easy2"
    return BACKEND_DIR / ".data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="EASY2_",
        env_file=BACKEND_DIR / ".env",
        extra="ignore",
    )

    data_dir: Path = Field(default_factory=default_data_dir)

    # Внешняя БД. Если не задана, поднимается встроенный PostgreSQL в data_dir.
    database_url: str | None = None
    pg_bin_dir: Path | None = None
    pg_port: int = 25432

    host: str = "0.0.0.0"
    port: int = 8000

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
