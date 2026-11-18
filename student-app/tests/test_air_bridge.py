import base64
import hashlib
import os
import socket
import struct
import time

import pytest

from app.radio.air_bridge import (
    OP_CLOSE,
    OP_PING,
    OP_TEXT,
    WS_GUID,
    AirBridge,
    FrameTooLarge,
    encode_frame,
    handshake_response,
    origin_allowed,
    take_frames,
)

KEY = base64.b64encode(b"0123456789abcdef").decode()


def _request(origin: str | None = "file://") -> bytes:
    lines = [
        "GET / HTTP/1.1",
        "Host: 127.0.0.1:47162",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {KEY}",
        "Sec-WebSocket-Version: 13",
    ]
    if origin is not None:
        lines.append(f"Origin: {origin}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


def _masked(opcode: int, payload: bytes) -> bytes:
    """Кадр от браузера: всегда с маской."""
    mask = os.urandom(4)
    body = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    length = len(payload)
    if length < 126:
        head = struct.pack("!BB", 0x80 | opcode, 0x80 | length)
    elif length < 65_536:
        head = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, length)
    else:
        head = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, length)
    return head + mask + body


@pytest.mark.parametrize(
    "origin", [None, "", "null", "file://", "http://localhost:8000", "http://127.0.0.1"]
)
def test_emulator_opened_from_disk_or_this_computer_may_connect(origin):
    assert origin_allowed(origin)


@pytest.mark.parametrize("origin", ["http://evil.example", "https://10.10.10.5"])
def test_other_sites_may_not_connect(origin):
    assert not origin_allowed(origin)


def test_handshake_accepts_emulator_with_rfc_accept_key():
    response, accepted = handshake_response(_request())

    expected = base64.b64encode(hashlib.sha1(KEY.encode() + WS_GUID).digest()).decode()
    assert accepted
    assert response.startswith(b"HTTP/1.1 101 ")
    assert f"Sec-WebSocket-Accept: {expected}\r\n".encode() in response


def test_handshake_refuses_foreign_page():
    response, accepted = handshake_response(_request("http://evil.example"))

    assert not accepted
    assert response.startswith(b"HTTP/1.1 403 ")


@pytest.mark.parametrize("size", [5, 300, 70_000])
def test_masked_frames_of_any_length_are_unmasked(size):
    payload = bytes(index % 251 for index in range(size))
    buffer = bytearray(_masked(OP_TEXT, payload))

    frames = take_frames(buffer)

    assert [(frame.opcode, frame.payload) for frame in frames] == [(OP_TEXT, payload)]
    assert buffer == b""


def test_partial_frame_waits_for_the_rest():
    data = _masked(OP_TEXT, b"hello") + _masked(OP_PING, b"")
    buffer = bytearray(data[:-3])

    first = take_frames(buffer)
    buffer += data[-3:]
    second = take_frames(buffer)

    assert [frame.payload for frame in first] == [b"hello"]
    assert [frame.opcode for frame in second] == [OP_PING]
    assert buffer == b""


def test_oversized_frame_is_rejected():
    buffer = bytearray(struct.pack("!BBQ", 0x81, 0x80 | 127, 1 << 30))

    with pytest.raises(FrameTooLarge):
        take_frames(buffer)


def test_server_frames_round_trip_through_parser():
    for size in (0, 125, 126, 65_535, 65_536):
        buffer = bytearray(encode_frame(OP_TEXT, b"x" * size))
        assert take_frames(buffer)[0].payload == b"x" * size


# --- Мост целиком: эмулятор → эфир → эмулятор ---


def _free_port(kind: int) -> int:
    with socket.socket(socket.AF_INET, kind) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _pump(qapp, condition, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.005)
    return False


class _Emulator:
    """Страница эмулятора, как её видит мост: WebSocket-клиент на 127.0.0.1."""

    def __init__(self, qapp, port: int, origin: str = "file://"):
        self.qapp = qapp
        self.sock = socket.create_connection(("127.0.0.1", port))
        self.sock.setblocking(False)
        self.data = b""
        self.sock.sendall(_request(origin))
        self.status = self._read_until(lambda: b"\r\n\r\n" in self.data)
        head, _, self.data = self.data.partition(b"\r\n\r\n")
        self.accepted = head.startswith(b"HTTP/1.1 101 ")

    def _read_until(self, condition) -> bool:
        def ready():
            try:
                chunk = self.sock.recv(65_536)
                if chunk:
                    self.data += chunk
            except BlockingIOError:
                pass
            return condition()

        return _pump(self.qapp, ready)

    def send(self, opcode: int, payload: bytes) -> None:
        self.sock.sendall(_masked(opcode, payload))

    def receive(self):
        buffer = bytearray()
        frames = []

        def got():
            nonlocal buffer
            buffer += self.data
            self.data = b""
            frames.extend(take_frames(buffer))
            return bool(frames)

        self._read_until(got)
        self.data = bytes(buffer)
        return frames

    def close(self):
        self.sock.close()


@pytest.fixture
def bridge(qapp):
    # Широковещание в тесте — на свой же адрес: пакет возвращается в мост, как из сети.
    air = AirBridge(
        ws_port=_free_port(socket.SOCK_STREAM),
        udp_port=_free_port(socket.SOCK_DGRAM),
        broadcast="127.0.0.1",
    )
    messages = []
    air.status_changed.connect(messages.append)
    air.start()
    assert air.running, messages
    yield air
    air.stop()


def test_packet_from_one_emulator_reaches_every_emulator(qapp, bridge):
    first, second = _Emulator(qapp, bridge.ws_port), _Emulator(qapp, bridge.ws_port)
    assert first.accepted and second.accepted
    assert _pump(qapp, lambda: bridge.connected_emulators == 2)

    packet = '{"v":1,"id":"a","n":1,"call":"СТАНЦИЯ-11","f":512000,"text":"Приём"}'.encode()
    first.send(OP_TEXT, packet)

    assert [(f.opcode, f.payload) for f in second.receive()] == [(OP_TEXT, packet)]
    assert [f.payload for f in first.receive()] == [packet]
    first.close()
    second.close()


def test_ping_gets_pong_and_close_is_answered(qapp, bridge):
    emulator = _Emulator(qapp, bridge.ws_port)

    emulator.send(OP_PING, b"hi")
    assert [(f.opcode, f.payload) for f in emulator.receive()] == [(0xA, b"hi")]

    emulator.send(OP_CLOSE, b"")
    assert [f.opcode for f in emulator.receive()] == [OP_CLOSE]
    assert _pump(qapp, lambda: bridge.connected_emulators == 0)
    emulator.close()


def test_page_reload_does_not_pile_up_closed_sockets(qapp, bridge):
    for _ in range(3):
        page = _Emulator(qapp, bridge.ws_port)
        assert _pump(qapp, lambda: bridge.connected_emulators == 1)
        page.close()
        assert _pump(qapp, lambda: bridge.connected_emulators == 0)

    last = _Emulator(qapp, bridge.ws_port)
    assert _pump(qapp, lambda: bridge.connected_emulators == 1)
    assert len(bridge._sockets) == 1
    last.close()


def test_foreign_page_is_refused(qapp, bridge):
    page = _Emulator(qapp, bridge.ws_port, origin="http://evil.example")

    assert not page.accepted
    assert bridge.connected_emulators == 0
    page.close()


def test_busy_port_means_another_bridge_is_already_running(qapp, bridge):
    second = AirBridge(ws_port=bridge.ws_port, udp_port=bridge.udp_port, broadcast="127.0.0.1")
    messages = []
    second.status_changed.connect(messages.append)

    second.start()

    assert not second.running
    assert "занят" in messages[0]
