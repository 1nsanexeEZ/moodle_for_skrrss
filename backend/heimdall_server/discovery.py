"""Поиск сервера в локальной сети.

Приложение студента отправляет широковещательный UDP-пакет `HEIMDALL_DISCOVER` на порт
DISCOVERY_PORT, сервер отвечает JSON с портом API. IP-адрес сервера студент берёт из
адреса отправителя ответа — так не нужно угадывать, какой из сетевых интерфейсов «правильный».
"""

import asyncio
import json
import logging
import socket

from heimdall_server import __version__

DISCOVERY_PORT = 41333
DISCOVERY_REQUEST = b"HEIMDALL_DISCOVER"

logger = logging.getLogger(__name__)


class DiscoveryProtocol(asyncio.DatagramProtocol):
    def __init__(self, http_port: int) -> None:
        self.http_port = http_port
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if data.strip() != DISCOVERY_REQUEST or self.transport is None:
            return
        reply = {
            "app": "heimdall",
            "version": __version__,
            "port": self.http_port,
            "name": socket.gethostname(),
        }
        self.transport.sendto(json.dumps(reply).encode(), addr)


async def start_discovery(
    http_port: int, port: int = DISCOVERY_PORT
) -> asyncio.DatagramTransport | None:
    """Запускает ответчик. Если порт занят, сервер работает и без автопоиска."""
    loop = asyncio.get_running_loop()
    try:
        transport, _ = await loop.create_datagram_endpoint(
            lambda: DiscoveryProtocol(http_port),
            local_addr=("0.0.0.0", port),
            allow_broadcast=True,
        )
    except OSError as exc:
        logger.warning("Автопоиск сервера недоступен (UDP %s): %s", port, exc)
        return None
    logger.info("Автопоиск сервера: UDP %s", port)
    return transport
