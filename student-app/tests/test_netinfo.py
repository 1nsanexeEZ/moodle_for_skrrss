import socket
from types import SimpleNamespace

from app import netinfo

ROUTE = """Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT
eth0\t00000000\t0101A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0
eth0\t0001A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0
eth1\t0002A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0
"""


def test_default_gateway_is_read_from_proc_route():
    assert netinfo.parse_proc_route(ROUTE) == {"eth0": "192.168.1.1"}


def _addr(address, netmask, family=socket.AF_INET):
    return SimpleNamespace(family=family, address=address, netmask=netmask)


def test_collect_keeps_up_ipv4_adapters_and_attaches_gateways(monkeypatch):
    monkeypatch.setattr(
        netinfo.psutil,
        "net_if_addrs",
        lambda: {
            "Ethernet": [
                _addr("192.168.1.2", "255.255.255.0"),
                _addr("fe80::1", None, socket.AF_INET6),
            ],
            "Ethernet 2": [_addr("10.10.10.57", "255.255.255.0")],
            "Loopback": [_addr("127.0.0.1", "255.0.0.0")],
            "Wi-Fi": [_addr("172.16.0.5", "255.255.0.0")],
        },
    )
    monkeypatch.setattr(
        netinfo.psutil,
        "net_if_stats",
        lambda: {"Wi-Fi": SimpleNamespace(isup=False)},
    )
    monkeypatch.setattr(netinfo, "_gateways", lambda _addresses: {"192.168.1.2": "192.168.1.1"})
    assert netinfo.collect() == [
        {
            "adapter": "Ethernet",
            "address": "192.168.1.2",
            "mask": "255.255.255.0",
            "gateway": "192.168.1.1",
        },
        {
            "adapter": "Ethernet 2",
            "address": "10.10.10.57",
            "mask": "255.255.255.0",
            "gateway": None,
        },
    ]


def test_windows_adapter_info_matches_the_sdk_layout():
    # sizeof(IP_ADAPTER_INFO) в 64-битной Windows — 704 байта, IP_ADDR_STRING — 48.
    if netinfo.ctypes.sizeof(netinfo.ctypes.c_void_p) == 8:
        assert netinfo.ctypes.sizeof(netinfo._IpAddrString) == 48
        assert netinfo.ctypes.sizeof(netinfo._IpAdapterInfo) == 704
