import asyncio
import json
import socket
import threading
from pathlib import Path

import httpx
import pytest

from heimdall_server.config import Settings
from heimdall_server.discovery import DISCOVERY_REQUEST, start_discovery
from heimdall_server.launcher import runtime
from heimdall_server.launcher.runtime import RuntimeCallbacks, ServerRuntime, pick_port


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _free_tcp_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def test_discovery_replies_with_port() -> None:
    port = _free_udp_port()
    transport = await start_discovery(http_port=8123, port=port)
    assert transport is not None
    loop = asyncio.get_running_loop()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.setblocking(False)
            client.sendto(b"something else", ("127.0.0.1", port))
            client.sendto(DISCOVERY_REQUEST, ("127.0.0.1", port))
            data = await asyncio.wait_for(loop.sock_recv(client, 1024), timeout=3)
        reply = json.loads(data)
        assert reply["app"] == "heimdall"
        assert reply["port"] == 8123
    finally:
        transport.close()


def test_pick_port_skips_busy_ports(monkeypatch: pytest.MonkeyPatch) -> None:
    busy = {8000, 8001}
    monkeypatch.setattr(runtime, "port_is_free", lambda port, host="0.0.0.0": port not in busy)
    assert pick_port(8000) == 8002

    busy = set(range(8000, 8100))
    with pytest.raises(RuntimeError, match="заняты"):
        pick_port(8000)


def test_runtime_starts_and_stops(database_url: str, tmp_path: Path) -> None:
    events: list[str] = []
    started = threading.Event()
    stopped = threading.Event()
    callbacks = RuntimeCallbacks(
        on_status=events.append,
        on_started=lambda port: started.set(),
        on_error=lambda message: events.append(f"error: {message}"),
        on_stopped=stopped.set,
    )
    settings = Settings(
        database_url=database_url,
        data_dir=tmp_path,
        web_dir=tmp_path / "no-web",
        host="127.0.0.1",
        port=_free_tcp_port(),
        discovery_port=_free_udp_port(),
    )
    runtime = ServerRuntime(settings, callbacks)
    runtime.start()
    try:
        assert started.wait(30), events
        health = httpx.get(f"http://127.0.0.1:{runtime.port}/api/health", timeout=5)
        assert health.json()["app"] == "Heimdall"
        assert "Обновление базы данных…" in events
    finally:
        runtime.stop()
    assert stopped.wait(5)
    assert not runtime.running
