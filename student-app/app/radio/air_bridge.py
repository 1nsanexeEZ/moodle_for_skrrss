"""Мост «Эфир» для эмулятора Р-161А-2М, встроенный в приложение обучающегося.

Делает то же, что r161_most.exe из файла эмулятора. Эмулятор в браузере подключается к мосту по
WebSocket на 127.0.0.1:47162, мост рассылает его «радиопакеты» широковещанием UDP на порт 47161
и передаёт эмулятору всё, что пришло из сети. Слышит ли станция корреспондента (частота, боковая,
род работы), решает сам эмулятор: мост пакеты не разбирает. Протокол тот же, что у r161_most.exe,
поэтому станции с приложением Heimdall и с отдельным мостом слышат друг друга.
"""

import base64
import hashlib
import struct
from dataclasses import dataclass

import shiboken6
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QAbstractSocket, QHostAddress, QTcpServer, QTcpSocket, QUdpSocket

from app.config import AIR_BROADCAST, AIR_UDP_PORT, AIR_WS_PORT

WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
# Заголовок запроса на подключение длиннее не бывает: дальше — не эмулятор.
MAX_HANDSHAKE_BYTES = 16_384
# Больше одного «радиопакета» в эфир не отправляем, как и r161_most.
MAX_PACKET_BYTES = 60_000
# Кадр больше этого от эмулятора не приходит: соединение рвём, а не копим память.
MAX_FRAME_BYTES = 1 << 20

OP_CONTINUATION = 0x0
OP_TEXT = 0x1
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA

FORBIDDEN = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n"


def origin_allowed(origin: str | None) -> bool:
    """Подключаться может только сам эмулятор: открытый с диска или с этого компьютера."""
    value = (origin or "").strip().lower()
    return value in ("", "null") or value.startswith(
        ("file://", "http://localhost", "http://127.0.0.1")
    )


def handshake_response(request: bytes) -> tuple[bytes, bool]:
    """Ответ на запрос WebSocket-подключения и признак, что подключение принято."""
    headers: dict[str, str] = {}
    for line in request.decode("latin-1").split("\r\n")[1:]:
        if ":" in line:
            name, value = line.split(":", 1)
            headers[name.strip().lower()] = value.strip()
    key = headers.get("sec-websocket-key")
    if not key or not origin_allowed(headers.get("origin")):
        return FORBIDDEN, False
    accept = base64.b64encode(hashlib.sha1(key.encode() + WS_GUID).digest()).decode()
    response = (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
    )
    return response.encode(), True


class FrameTooLarge(ValueError):
    pass


@dataclass(frozen=True)
class Frame:
    opcode: int
    payload: bytes


def take_frames(buffer: bytearray) -> list[Frame]:
    """Забирает из буфера все целые кадры от эмулятора; недошедший хвост остаётся в буфере."""
    frames: list[Frame] = []
    offset = 0
    while len(buffer) - offset >= 2:
        first, second = buffer[offset], buffer[offset + 1]
        length = second & 0x7F
        position = offset + 2
        if length == 126:
            if len(buffer) - position < 2:
                break
            (length,) = struct.unpack_from("!H", buffer, position)
            position += 2
        elif length == 127:
            if len(buffer) - position < 8:
                break
            (length,) = struct.unpack_from("!Q", buffer, position)
            position += 8
        if length > MAX_FRAME_BYTES:
            raise FrameTooLarge(length)
        mask = b""
        if second & 0x80:
            if len(buffer) - position < 4:
                break
            mask = bytes(buffer[position : position + 4])
            position += 4
        if len(buffer) - position < length:
            break
        payload = bytearray(buffer[position : position + length])
        if mask:
            for index in range(length):
                payload[index] ^= mask[index % 4]
        frames.append(Frame(first & 0x0F, bytes(payload)))
        offset = position + length
    del buffer[:offset]
    return frames


def encode_frame(opcode: int, payload: bytes) -> bytes:
    """Кадр от моста к эмулятору: без маски, одним куском."""
    length = len(payload)
    if length < 126:
        head = struct.pack("!BB", 0x80 | opcode, length)
    elif length < 65_536:
        head = struct.pack("!BBH", 0x80 | opcode, 126, length)
    else:
        head = struct.pack("!BBQ", 0x80 | opcode, 127, length)
    return head + payload


class _Client:
    def __init__(self, socket: QTcpSocket) -> None:
        self.socket = socket
        self.buffer = bytearray()
        self.open = False


class AirBridge(QObject):
    """Мост работает, пока обучающийся в дисциплине СКРС; на тесте и при выходе — остановлен."""

    status_changed = Signal(str)

    def __init__(
        self,
        ws_port: int = AIR_WS_PORT,
        udp_port: int = AIR_UDP_PORT,
        broadcast: str = AIR_BROADCAST,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.ws_port = ws_port
        self.udp_port = udp_port
        self.broadcast = QHostAddress(broadcast)
        self._server: QTcpServer | None = None
        self._udp: QUdpSocket | None = None
        # Эмуляторы на связи; _sockets — все принятые сокеты, пока мост их не удалил.
        self._clients: dict[QTcpSocket, _Client] = {}
        self._sockets: list[QTcpSocket] = []

    @property
    def running(self) -> bool:
        return self._server is not None

    @property
    def connected_emulators(self) -> int:
        return sum(1 for client in self._clients.values() if client.open)

    def start(self) -> None:
        if self._server is not None:
            return
        server = QTcpServer(self)
        if not server.listen(QHostAddress(QHostAddress.SpecialAddress.LocalHost), self.ws_port):
            server.deleteLater()
            # Скорее всего, уже запущен r161_most.exe: эмулятор подключится к нему, эфир будет.
            self.status_changed.emit(
                f"Порт {self.ws_port} занят — эмулятор подключится к уже запущенному мосту «Эфир»."
            )
            return
        udp = QUdpSocket(self)
        bound = udp.bind(
            QHostAddress(QHostAddress.SpecialAddress.AnyIPv4),
            self.udp_port,
            QAbstractSocket.BindFlag.ShareAddress | QAbstractSocket.BindFlag.ReuseAddressHint,
        )
        if not bound:
            error = udp.errorString()
            udp.deleteLater()
            server.close()
            server.deleteLater()
            self.status_changed.emit(
                f"Мост «Эфир» не запущен: UDP-порт {self.udp_port} недоступен ({error})."
            )
            return
        server.newConnection.connect(self._accept)
        udp.readyRead.connect(self._read_air)
        self._server, self._udp = server, udp
        self.status_changed.emit(
            "Мост «Эфир» запущен. Держите Heimdall открытым, пока работаете на станции."
        )

    def stop(self) -> None:
        self._reap(everything=True)
        if self._server is not None:
            self._server.close()
            self._server.deleteLater()
            self._server = None
        if self._udp is not None:
            self._udp.close()
            self._udp.deleteLater()
            self._udp = None

    # --- Эмулятор на этом компьютере ---

    def _accept(self) -> None:
        self._reap()
        server = self._server
        while server is not None and server.hasPendingConnections():
            socket = server.nextPendingConnection()
            self._sockets.append(socket)
            self._clients[socket] = _Client(socket)
            socket.readyRead.connect(lambda s=socket: self._read_client(s))
            socket.disconnected.connect(lambda s=socket: self._on_disconnected(s))

    def _read_client(self, socket: QTcpSocket) -> None:
        client = self._clients.get(socket)
        if client is None:
            return
        client.buffer += bytes(socket.readAll().data())
        if not client.open and not self._handshake(client):
            return
        try:
            frames = take_frames(client.buffer)
        except FrameTooLarge:
            self._drop(socket)
            socket.abort()
            return
        for frame in frames:
            if frame.opcode == OP_CLOSE:
                socket.write(encode_frame(OP_CLOSE, b""))
                self._drop(socket)
                socket.disconnectFromHost()
                return
            if frame.opcode == OP_PING:
                socket.write(encode_frame(OP_PONG, frame.payload))
            elif frame.opcode == OP_TEXT and 0 < len(frame.payload) <= MAX_PACKET_BYTES:
                if self._udp is not None:
                    self._udp.writeDatagram(frame.payload, self.broadcast, self.udp_port)

    def _handshake(self, client: _Client) -> bool:
        head, separator, rest = bytes(client.buffer).partition(b"\r\n\r\n")
        if not separator:
            if len(client.buffer) > MAX_HANDSHAKE_BYTES:
                self._drop(client.socket)
                client.socket.abort()
            return False
        response, accepted = handshake_response(head)
        client.socket.write(response)
        if not accepted:
            self._drop(client.socket)
            client.socket.disconnectFromHost()
            return False
        client.open = True
        client.buffer = bytearray(rest)
        self.status_changed.emit("Эмулятор подключился к эфиру.")
        return True

    def _on_disconnected(self, socket: QTcpSocket) -> None:
        # Удалять сокет из его же сигнала нельзя, а deleteLater() из обработчика PySide роняет
        # процесс, если мост удалят раньше: закрытый сокет удалит _reap при следующем подключении.
        self._drop(socket)

    def _drop(self, socket: QTcpSocket) -> None:
        self._clients.pop(socket, None)

    def _reap(self, everything: bool = False) -> None:
        """Удаляет закрытые сокеты, а при остановке моста — все. Не из сигналов самих сокетов."""
        alive: list[QTcpSocket] = []
        for socket in self._sockets:
            closed = socket.state() == QAbstractSocket.SocketState.UnconnectedState
            if not (everything or closed):
                alive.append(socket)
                continue
            self._drop(socket)
            socket.readyRead.disconnect()
            socket.disconnected.disconnect()
            socket.abort()
            shiboken6.delete(socket)
        self._sockets = alive

    # --- Эфир: все компьютеры сети ---

    def _read_air(self) -> None:
        udp = self._udp
        while udp is not None and udp.hasPendingDatagrams():
            data = bytes(udp.receiveDatagram().data().data())
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            frame = encode_frame(OP_TEXT, data)
            for client in list(self._clients.values()):
                if client.open:
                    client.socket.write(frame)
