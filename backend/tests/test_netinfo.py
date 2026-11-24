import socket
from types import SimpleNamespace

import pytest

from heimdall_server import netinfo


def test_lan_addresses_prefers_physical_private_networks(monkeypatch: pytest.MonkeyPatch) -> None:
    def addr(ip: str) -> SimpleNamespace:
        return SimpleNamespace(family=socket.AF_INET, address=ip)

    interfaces = {
        "happ-tun": [addr("172.18.0.1")],
        "vEthernet (WSL)": [addr("172.17.240.1")],
        "Ethernet 2": [addr("10.0.5.20")],
        "Беспроводная сеть": [addr("192.168.3.66")],
        "Ethernet": [addr("169.254.34.242")],
        "Отключённый адаптер": [addr("192.168.50.1")],
        "Loopback Pseudo-Interface 1": [addr("127.0.0.1")],
    }
    stats = {name: SimpleNamespace(isup=True) for name in interfaces}
    stats["Отключённый адаптер"] = SimpleNamespace(isup=False)
    monkeypatch.setattr(netinfo.psutil, "net_if_addrs", lambda: interfaces)
    monkeypatch.setattr(netinfo.psutil, "net_if_stats", lambda: stats)

    assert netinfo.lan_addresses() == ["192.168.3.66", "10.0.5.20", "172.17.240.1", "172.18.0.1"]


def test_classroom_network_comes_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """Аудитория — 10.10.10.0/24: её адрес обучающимся показывается раньше домашней 192.168.x."""
    interfaces = {
        "Беспроводная сеть": [SimpleNamespace(family=socket.AF_INET, address="192.168.3.66")],
        "Ethernet": [SimpleNamespace(family=socket.AF_INET, address="10.10.10.100")],
    }
    stats = {name: SimpleNamespace(isup=True) for name in interfaces}
    monkeypatch.setattr(netinfo.psutil, "net_if_addrs", lambda: interfaces)
    monkeypatch.setattr(netinfo.psutil, "net_if_stats", lambda: stats)

    assert netinfo.lan_addresses() == ["10.10.10.100", "192.168.3.66"]
