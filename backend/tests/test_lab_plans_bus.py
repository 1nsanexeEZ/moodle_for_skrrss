"""РМ № 1, № 2 и № 3 на одной шине ПЧ и одном коммутаторе: их планы № 1 не мешают друг другу.

Занятия идут одновременно, по умолчанию на каждом РМ план № 1. Поэтому планы № 1 всех РМ
проверяются попарно: несущие на ПЧ не пересекаются, сети и SVLAN не совпадают.
Частоты считаются на шине — в ПЧ, с LO и спектральной инверсией каждого РМ: у РМ № 1 и № 2 тракты
С-диапазона (приём со SpInv, ПЧ = LO − RF), у РМ № 3 — Ku (ПЧ = RF − LO).
"""

import ipaddress
from itertools import combinations

from heimdall_server.services import r448tn_progress as rm1
from heimdall_server.services import rm2_progress as rm2
from heimdall_server.services import rm3_progress as rm3
from heimdall_server.services.modem_checks import IF_MAX_KHZ, IF_MIN_KHZ

Band = tuple[int, int]
# Зазор нужен не меньше полосы поиска несущей (Carrier search bw): иначе демодулятор захватит чужую.
# РМ № 2 проверяет Site setup по правилам РМ № 1 (r448tn_progress.site_items), полоса у них одна.
SEARCH_BW_KHZ = {
    "РМ № 1": rm1.SEARCH_BW_KHZ,
    "РМ № 2": rm1.SEARCH_BW_KHZ,
    "РМ № 3": rm3.REFERENCE_PLAN.search_bw_khz,
}
# Планы № 1 сняты с настроенных рабочих мест и стоят близко: РМ № 2 примыкает к каналам TDMA РМ № 3
# вплотную. Остальные пары держат полный зазор между несущими.
REFERENCE_GAPS_KHZ = {
    (("РМ № 2", 1), ("РМ № 3", 1)): 0,
}


def _band(center_khz: int, symbol_rate_ksps: int, rolloff_percent: int = 20) -> Band:
    """Занятая полоса несущей: SymRate × (1 + rolloff) вокруг центра."""
    half = symbol_rate_ksps * (100 + rolloff_percent) // 200
    return center_khz - half, center_khz + half


def _rm1_bands() -> list[Band]:
    pair = rm1.default_assignment()
    rate = rm1.SYMBOL_RATE_KSPS
    return [
        *(_band(s.tx_khz - rm1.TX_LO_KHZ, rate) for s in (pair.station1, pair.station2)),
        *(_band(rm1.RX_LO_KHZ - s.rx_khz, rate) for s in (pair.station1, pair.station2)),
    ]


def _rm2_bands() -> list[Band]:
    plan = rm2.default_assignment()
    forward, inward = rm2.FORWARD_SYMBOL_RATE_KSPS, rm2.RETURN_SYMBOL_RATE_KSPS
    return [
        _band(plan.hub.tx_khz - rm1.TX_LO_KHZ, forward),
        _band(plan.station1.tx_khz - rm1.TX_LO_KHZ, inward),
        _band(plan.station2.tx_khz - rm1.TX_LO_KHZ, inward),
        _band(rm1.RX_LO_KHZ - plan.station1.rx_khz, forward),
        _band(rm1.RX_LO_KHZ - plan.station2.rx_khz, forward),
        _band(rm1.RX_LO_KHZ - plan.hub.rx_khz, inward),
        _band(rm1.RX_LO_KHZ - plan.inroute.rx_khz, inward),
    ]


def _rm3_bands() -> list[Band]:
    return rm3.if_bands(rm3.assigned_plan(rm3.default_assignment()))


def _groups() -> dict[tuple[str, int], list[Band]]:
    """Полосы на ПЧ группы (пары) плана № 1 каждого РМ."""
    return {("РМ № 1", 1): _rm1_bands(), ("РМ № 2", 1): _rm2_bands(), ("РМ № 3", 1): _rm3_bands()}


def _span(bands: list[Band]) -> Band:
    return min(low for low, _ in bands), max(high for _, high in bands)


def test_every_carrier_is_inside_the_modem_range():
    for key, bands in _groups().items():
        assert all(IF_MIN_KHZ <= low and high <= IF_MAX_KHZ for low, high in bands), key


def test_plans_of_all_rms_do_not_overlap_on_the_bus():
    groups = _groups()
    for (first, first_bands), (second, second_bands) in combinations(groups.items(), 2):
        # Наименьший зазор между несущими разных групп: группа может стоять в промежутке между
        # несущими другой (РМ № 1 — между прямым и обратными каналами РМ № 2).
        gap = min(
            max(low, other_low) - min(high, other_high)
            for low, high in first_bands
            for other_low, other_high in second_bands
        )
        assert gap >= 0, (first, second)
        pair = (first, second)
        if pair in REFERENCE_GAPS_KHZ:
            assert gap == REFERENCE_GAPS_KHZ[pair], pair
        else:
            assert gap >= max(SEARCH_BW_KHZ[first[0]], SEARCH_BW_KHZ[second[0]]), (pair, gap)


def test_layout_on_the_bus():
    """Снизу вверх: РМ № 3, вплотную к нему прямой канал РМ № 2, через 1940 кГц — РМ № 1, через
    1104 кГц — обратные каналы РМ № 2."""
    groups = _groups()
    assert _span(groups["РМ № 3", 1]) == (1_345_020, 1_356_636)
    assert _span(groups["РМ № 2", 1]) == (1_356_636, 1_365_936)
    assert _span(groups["РМ № 1", 1]) == (1_360_220, 1_362_176)
    forward = groups["РМ № 2", 1][0]
    returns = groups["РМ № 2", 1][1:3]
    assert forward == (1_356_636, 1_358_280)
    assert sorted(returns) == [(1_363_280, 1_364_108), (1_365_108, 1_365_936)]


def _nodes() -> dict[str, list[tuple[ipaddress.IPv4Network, int]]]:
    """Сеть /24 и свой SVLAN каждого модема, который передаёт данные, в плане № 1 каждого РМ.
    Inroute РМ № 2 стоит в сети центра и своего SVLAN не имеет."""

    def net(address: str) -> ipaddress.IPv4Network:
        return ipaddress.IPv4Network(f"{address}/24", strict=False)

    pair, group2, group3 = (
        rm1.default_assignment(),
        rm2.default_assignment(),
        rm3.default_assignment(),
    )
    return {
        "РМ № 1": [(net(s.ip_address), s.svlan) for s in (pair.station1, pair.station2)],
        "РМ № 2": [
            (net(m.ip_address), m.svlan) for m in (group2.hub, group2.station1, group2.station2)
        ],
        "РМ № 3": [
            (net(m.ip_address), m.svlan)
            for m in (group3.hub, group3.station1, group3.station2, group3.station3)
        ],
    }


def test_networks_and_svlans_are_unique_across_all_rms():
    nodes = _nodes()
    assert [len(items) for items in nodes.values()] == [2, 3, 4]
    networks = [network for items in nodes.values() for network, _ in items]
    svlans = [svlan for items in nodes.values() for _, svlan in items]
    assert len(set(networks)) == len(networks)
    assert len(set(svlans)) == len(svlans)
    # Inroute РМ № 2 — в сети своего центра, чужих сетей не занимает.
    group = rm2.default_assignment()
    inroute = ipaddress.IPv4Network(f"{group.inroute.ip_address}/24", strict=False)
    assert inroute == ipaddress.IPv4Network(f"{group.hub.ip_address}/24", strict=False)
