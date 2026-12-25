"""Константы приложения студента."""

import os
from typing import Final

APP_NAME: Final = "Heimdall"
APP_VERSION: Final = "1.0.12"
RELEASE_DATE: Final = "25.12.2026"
AUTHORS: Final = ("Пиминов М.А. 333gr", "Паршиков Р.Е. 333gr", "Остриков В.А. 333gr")

DEFAULT_SERVER_PORT: Final = 80  # сервер в Docker; лаунчер на 8000 находит автопоиск
LAB_ROUTER_URL: Final = os.environ.get("HEIMDALL_LAB_ROUTER_URL", "http://127.0.0.1:8765").rstrip(
    "/"
)
LAB_DEVICE_PROTOCOL: Final = (
    os.environ.get("HEIMDALL_LAB_DEVICE_PROTOCOL", "simulator").strip().lower()
)

# Автопоиск сервера в локальной сети (см. app/discovery.py и backend discovery.py).
DISCOVERY_PORT: Final = 41333
DISCOVERY_REQUEST: Final = b"HEIMDALL_DISCOVER"
DISCOVERY_TIMEOUT_MS: Final = 1500
# Подсети, где ищем сервер адрес за адресом: сеть аудитории 10.10.10.0/24 — в ней сервер, модемы и
# компьютеры обучающихся. Запрос уходит и на широковещательный адрес подсети, и на каждый адрес по
# отдельности: широковещание может уйти не в тот сетевой адаптер или не дойти до сервера в Docker, а
# прямой запрос дойдёт.
DISCOVERY_SUBNETS: Final = ("10.10.10.0/24",)

# Мост «Эфир» эмулятора Р-161А-2М (СКРС), порты как у r161_most.exe из файла эмулятора: эфир —
# широковещание UDP, одинаковое на всех компьютерах; эмулятор в браузере — WebSocket на 127.0.0.1.
AIR_UDP_PORT: Final = 47161
AIR_WS_PORT: Final = 47162
AIR_BROADCAST: Final = "255.255.255.255"

# Сетевые таймауты и интервалы.
REQUEST_TIMEOUT_MS: Final = 10_000
# Как часто автосохранять/опрашивать статус попытки, пока идёт тест.
POLL_INTERVAL_MS: Final = 3_000
# Как часто опрашивать статус, пока попытка заблокирована (ждём решения преподавателя).
LOCKED_POLL_INTERVAL_MS: Final = 1_500
LAB_POLL_INTERVAL_MS: Final = 3_000

# Текст на весь экран при поимке на списывании.
CHEAT_BANNER: Final = "НЕ УМЕЕШЬ СПИСЫВАТЬ — НЕ ПРОБУЙ!"
