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
from PySide6.QtNetwork import QAbstractSocket, QHostAddress, QNetworkInterface, QUdpSocket

from app.config import (
    DEFAULT_SERVER_PORT,
    DISCOVERY_PORT,
    DISCOVERY_REQUEST,
    DISCOVERY_SUBNETS,
    DISCOVERY_TIMEOUT_MS,
)
from app.models import ServerInfo

DiscoveryCallback = Callable[[ServerInfo | None], None]


def interface_broadcasts() -> list[str]:
    """Широковещательные адреса всех поднятых IPv4-адаптеров этого компьютера.

    255.255.255.255 Windows отправляет только через один адаптер, а у ПК обучающегося их бывает
    несколько (сеть аудитории, кабель к модему). Широковещание подсети уходит через свой адаптер.
    """
    addresses: list[str] = []
    for interface in QNetworkInterface.allInterfaces():
        flags = interface.flags()
        if not (flags & QNetworkInterface.InterfaceFlag.IsUp) or (
            flags & QNetworkInterface.InterfaceFlag.IsLoopBack
        ):
            continue
        for entry in interface.addressEntries():
            ip = entry.ip()
            if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                continue
            broadcast = entry.broadcast().toString()
            if broadcast and broadcast not in addresses:
                addresses.append(broadcast)
    return addresses


def discovery_targets(
    subnets: tuple[str, ...] = DISCOVERY_SUBNETS, local_broadcasts: list[str] | None = None
) -> list[QHostAddress]:
    """Куда слать запрос: сначала все широковещательные адреса и localhost, затем подсети адрес
    за адресом — по очереди, начиная с первой."""
    if local_broadcasts is None:
        local_broadcasts = interface_broadcasts()
    networks = [ipaddress.ip_network(subnet) for subnet in subnets]
    first = ["255.255.255.255", "127.0.0.1"]
    for address in [*(str(n.broadcast_address) for n in networks), *local_broadcasts]:
        if address not in first:
            first.append(address)
    hosts = [str(host) for network in networks for host in network.hosts()]
    return [QHostAddress(address) for address in first + hosts]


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
        # Рассылаем на широковещательные адреса, на localhost (сервер на этом же компьютере) и по
        # подсетям из DISCOVERY_SUBNETS: каждому адресу по отдельности.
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
