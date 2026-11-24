"""Адрес, маска и шлюз сетевых адаптеров этого компьютера для вкладки «Сеть обучающихся» в кабинете.

Адреса и маски отдаёт psutil: на Windows ключ — имя подключения из «Сетевых подключений»
(«Ethernet», «Ethernet 2»). Шлюзов в psutil нет, их даёт GetAdaptersInfo из iphlpapi.dll: он
возвращает адреса строками, без перевода на язык системы, и работает без запуска ipconfig или
PowerShell — у приложения нет консольных окон и лишних процессов. Шлюз привязывается к адаптеру по
IP-адресу. Вне Windows шлюзы берутся из /proc/net/route (запуск из исходников на Linux).
"""

from __future__ import annotations

import ctypes
import ipaddress
import socket
import sys
from pathlib import Path
from typing import TypedDict

import psutil

MAX_ADAPTERS = 16


class Adapter(TypedDict):
    adapter: str
    address: str
    mask: str
    gateway: str | None


def _usable_ipv4(value: str | None) -> str | None:
    try:
        address = ipaddress.IPv4Address((value or "").strip())
    except ValueError:
        return None
    return None if address.is_unspecified else str(address)


# --- шлюзы на Windows: GetAdaptersInfo ------------------------------------------------------------


class _IpAddrString(ctypes.Structure):
    """IP_ADDR_STRING. DWORD — 4 байта и в 64-битной Windows: поля заданы c_uint32, не c_ulong."""


_IpAddrString._fields_ = [
    ("Next", ctypes.POINTER(_IpAddrString)),
    ("IpAddress", ctypes.c_char * 16),
    ("IpMask", ctypes.c_char * 16),
    ("Context", ctypes.c_uint32),
]


class _IpAdapterInfo(ctypes.Structure):
    pass


_IpAdapterInfo._fields_ = [
    ("Next", ctypes.POINTER(_IpAdapterInfo)),
    ("ComboIndex", ctypes.c_uint32),
    ("AdapterName", ctypes.c_char * 260),
    ("Description", ctypes.c_char * 132),
    ("AddressLength", ctypes.c_uint32),
    ("Address", ctypes.c_ubyte * 8),
    ("Index", ctypes.c_uint32),
    ("Type", ctypes.c_uint32),
    ("DhcpEnabled", ctypes.c_uint32),
    ("CurrentIpAddress", ctypes.POINTER(_IpAddrString)),
    ("IpAddressList", _IpAddrString),
    ("GatewayList", _IpAddrString),
    ("DhcpServer", _IpAddrString),
    ("HaveWins", ctypes.c_int32),
    ("PrimaryWinsServer", _IpAddrString),
    ("SecondaryWinsServer", _IpAddrString),
    ("LeaseObtained", ctypes.c_int64),
    ("LeaseExpires", ctypes.c_int64),
]

_ERROR_BUFFER_OVERFLOW = 111


def _addr_list(first: _IpAddrString) -> list[str]:
    result = []
    node: _IpAddrString | None = first
    while node is not None:
        if address := _usable_ipv4(node.IpAddress.decode("ascii", "replace")):
            result.append(address)
        node = node.Next.contents if node.Next else None
    return result


def _windows_gateways() -> dict[str, str]:
    """IP-адрес адаптера → его шлюз по умолчанию."""
    get_info = ctypes.windll.iphlpapi.GetAdaptersInfo  # type: ignore[attr-defined]
    size = ctypes.c_ulong(16 * 1024)
    for _ in range(3):  # список мог вырасти между вызовами
        buffer = ctypes.create_string_buffer(size.value)
        code = get_info(buffer, ctypes.byref(size))
        if code != _ERROR_BUFFER_OVERFLOW:
            break
    if code != 0:
        return {}
    gateways: dict[str, str] = {}
    info: _IpAdapterInfo | None = ctypes.cast(buffer, ctypes.POINTER(_IpAdapterInfo)).contents
    while info is not None:
        gateway = next(iter(_addr_list(info.GatewayList)), None)
        if gateway:
            for address in _addr_list(info.IpAddressList):
                gateways.setdefault(address, gateway)
        info = info.Next.contents if info.Next else None
    return gateways


# --- шлюзы на Linux: /proc/net/route -------------------------------------------------------------


def parse_proc_route(text: str) -> dict[str, str]:
    """Интерфейс → шлюз маршрута по умолчанию из /proc/net/route."""
    gateways: dict[str, str] = {}
    for line in text.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 3 or fields[1] != "00000000":
            continue
        try:
            gateway = socket.inet_ntoa(int(fields[2], 16).to_bytes(4, "little"))
        except (ValueError, OverflowError):
            continue
        if _usable_ipv4(gateway):
            gateways.setdefault(fields[0], gateway)
    return gateways


def _linux_gateways(addresses: dict[str, list[tuple[str, str]]]) -> dict[str, str]:
    try:
        by_interface = parse_proc_route(Path("/proc/net/route").read_text())
    except OSError:
        return {}
    return {
        address: by_interface[name]
        for name, pairs in addresses.items()
        if name in by_interface
        for address, _ in pairs
    }


def _gateways(addresses: dict[str, list[tuple[str, str]]]) -> dict[str, str]:
    try:
        return _windows_gateways() if sys.platform == "win32" else _linux_gateways(addresses)
    except (OSError, ValueError, AttributeError):
        return {}


# --- адаптеры ------------------------------------------------------------------------------------


def _addresses() -> dict[str, list[tuple[str, str]]]:
    """Включённые адаптеры → [(адрес, маска)], без петли."""
    stats = psutil.net_if_stats()
    result: dict[str, list[tuple[str, str]]] = {}
    for name, items in psutil.net_if_addrs().items():
        if name in stats and not stats[name].isup:
            continue
        for item in items:
            if item.family != socket.AF_INET:
                continue
            address, mask = _usable_ipv4(item.address), _usable_ipv4(item.netmask)
            if address is None or ipaddress.IPv4Address(address).is_loopback:
                continue
            result.setdefault(name, []).append((address, mask or ""))
    return result


def collect() -> list[Adapter]:
    """Адреса этого компьютера: адаптер, IPv4, маска и шлюз (None — шлюза нет)."""
    try:
        addresses = _addresses()
    except (OSError, RuntimeError):
        return []
    gateways = _gateways(addresses)
    adapters: list[Adapter] = [
        Adapter(adapter=name, address=address, mask=mask, gateway=gateways.get(address))
        for name, pairs in sorted(addresses.items())
        for address, mask in pairs
    ]
    return adapters[:MAX_ADAPTERS]
