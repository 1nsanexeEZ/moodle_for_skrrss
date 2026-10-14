"""Константы приложения студента."""

from typing import Final

APP_NAME: Final = "Heimdall"
APP_VERSION: Final = "0.1.0"
AUTHORS: Final = ("Piminov M.A. 333gr", "Parshikov R.E. 333gr", "Ostrikov V.A. 333gr")

DEFAULT_SERVER_PORT: Final = 8000

# Автопоиск сервера в локальной сети (см. app/discovery.py и backend discovery.py).
DISCOVERY_PORT: Final = 41333
DISCOVERY_REQUEST: Final = b"HEIMDALL_DISCOVER"
DISCOVERY_TIMEOUT_MS: Final = 1500

# Сетевые таймауты и интервалы.
REQUEST_TIMEOUT_MS: Final = 10_000
# Как часто автосохранять/опрашивать статус попытки, пока идёт тест.
POLL_INTERVAL_MS: Final = 3_000
# Как часто опрашивать статус, пока попытка заблокирована (ждём решения преподавателя).
LOCKED_POLL_INTERVAL_MS: Final = 1_500

# Текст на весь экран при поимке на списывании.
CHEAT_BANNER: Final = "НЕ УМЕЕШЬ СПИСЫВАТЬ — НЕ ПРОБУЙ!"
