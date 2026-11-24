"""Адреса компьютера преподавателя, по которым студенты могут подключиться к серверу.

Маршрут по умолчанию не годится как подсказка: на ноутбуке он часто ведёт через VPN или
виртуальный адаптер (WSL, Docker, VMware), а студенты сидят в обычной сети аудитории.
Поэтому сначала идут физические интерфейсы с частными адресами, виртуальные — в конце. Сеть
аудитории 10.10.10.0/24 (сервер, модемы и компьютеры обучающихся) — первой из частных.
"""

import ipaddress
import socket

import psutil

VIRTUAL_MARKERS = (
    "vethernet",
    "virtualbox",
    "vmware",
    "hyper-v",
    "wsl",
    "docker",
    "loopback",
    "bluetooth",
    "tun",
    "tap",
    "vpn",
    "wireguard",
    "openvpn",
    "happ",
    "zerotier",
    "tailscale",
    "radmin",
    "hamachi",
)


def _is_virtual(interface_name: str) -> bool:
    name = interface_name.lower()
    return any(marker in name for marker in VIRTUAL_MARKERS)


CLASSROOM_NETWORK = ipaddress.IPv4Network("10.10.10.0/24")


def _private_rank(address: str) -> int:
    ip = ipaddress.IPv4Address(address)
    if ip in CLASSROOM_NETWORK:
        return -1
    if ip in ipaddress.IPv4Network("192.168.0.0/16"):
        return 0
    if ip in ipaddress.IPv4Network("10.0.0.0/8"):
        return 1
    if ip in ipaddress.IPv4Network("172.16.0.0/12"):
        return 2
    return 3


def lan_addresses() -> list[str]:
    """IPv4-адреса компьютера, самый вероятный адрес в сети аудитории — первым."""
    stats = psutil.net_if_stats()
    candidates: list[tuple[bool, int, str]] = []
    for name, addresses in psutil.net_if_addrs().items():
        if name in stats and not stats[name].isup:
            continue
        for addr in addresses:
            if addr.family != socket.AF_INET:
                continue
            if addr.address.startswith(("127.", "169.254.")):
                continue
            candidates.append((_is_virtual(name), _private_rank(addr.address), addr.address))
    candidates.sort()
    seen: set[str] = set()
    result = []
    for _, _, address in candidates:
        if address not in seen:
            seen.add(address)
            result.append(address)
    return result
