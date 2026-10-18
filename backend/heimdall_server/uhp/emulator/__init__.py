"""Эмулятор модемов UHP-20X для разработки и демонстрации без оборудования.

Запуск: `uv run heimdall-server uhp-emulator --modems 4`. Каждый модем слушает свой порт
и отдаёт веб-интерфейс в разметке настоящей прошивки — его можно настраивать в браузере.
"""

from heimdall_server.uhp.emulator.app import build_air, create_emulator_app, serve
from heimdall_server.uhp.emulator.state import Air, EmulatedModem

__all__ = ["Air", "EmulatedModem", "build_air", "create_emulator_app", "serve"]
