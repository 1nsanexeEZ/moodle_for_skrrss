"""Автопоиск сервера Heimdall в локальной сети.

Приложение рассылает широковещательный UDP-пакет; сервер отвечает JSON с портом API, а его
IP берётся из адреса отправителя ответа — не нужно угадывать нужный сетевой интерфейс.
Поиск асинхронный (QUdpSocket), интерфейс при этом не блокируется.
"""

from __future__ import annotations

import ipaddress
import json
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer
from PySide6.QtNetwork import QHostAddress, QUdpSocket

from app.config import (
    DEFAULT_SERVER_PORT,
    DISCOVERY_PORT,
    DISCOVERY_REQUEST,
    DISCOVERY_SUBNET,
    DISCOVERY_TIMEOUT_MS,
)
from app.models import ServerInfo

DiscoveryCallback = Callable[[ServerInfo | None], None]


def discovery_targets(subnet: str = DISCOVERY_SUBNET) -> list[QHostAddress]:
    """Куда слать запрос: широковещательный адрес, localhost, затем вся подсеть `subnet`."""
    network = ipaddress.ip_network(subnet)
    return [
        QHostAddress(QHostAddress.SpecialAddress.Broadcast),
        QHostAddress(QHostAddress.SpecialAddress.LocalHost),
        QHostAddress(str(network.broadcast_address)),
        *(QHostAddress(str(host)) for host in network.hosts()),
    ]


class ServerDiscovery(QObject):
    """Один сеанс поиска. Вызывает callback с первым ответившим сервером или None по таймауту."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._socket = QUdpSocket(self)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._callback: DiscoveryCallback | None = None
        self._finished = False
        self._socket.readyRead.connect(self._on_ready_read)
        self._timer.timeout.connect(self._on_timeout)

    def search(self, callback: DiscoveryCallback) -> None:
        self._callback = callback
        self._finished = False
        if not self._socket.bind(QHostAddress(QHostAddress.SpecialAddress.AnyIPv4), 0):
            self._deliver(None)
            return
        # Рассылаем на широковещательный адрес, на localhost (сервер на этом же компьютере) и по
        # подсети модемов: её широковещательному адресу и каждому адресу по отдельности.
        for target in discovery_targets():
            self._socket.writeDatagram(DISCOVERY_REQUEST, target, DISCOVERY_PORT)
        self._timer.start(DISCOVERY_TIMEOUT_MS)

    def _on_ready_read(self) -> None:
        while self._socket.hasPendingDatagrams():
            datagram = self._socket.receiveDatagram()
            try:
                reply = json.loads(bytes(datagram.data()).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(reply, dict) or reply.get("app") != "heimdall":
                continue
            host = datagram.senderAddress().toString()
            port = int(reply.get("port", 0)) or DEFAULT_SERVER_PORT
            info = ServerInfo(
                base_url=f"http://{host}:{port}",
                name=str(reply.get("name") or host),
                version=str(reply.get("version") or ""),
            )
            self._deliver(info)
            return

    def _on_timeout(self) -> None:
        self._deliver(None)

    def _deliver(self, info: ServerInfo | None) -> None:
        if self._finished:
            return
        self._finished = True
        self._timer.stop()
        self._socket.close()
        if self._callback is not None:
            self._callback(info)
