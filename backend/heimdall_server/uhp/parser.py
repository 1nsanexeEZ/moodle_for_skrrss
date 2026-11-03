"""Разбор страниц UHP-20X (прошивка 3.5.0.43) в модели из `models.py`.

Имена полей форм (`df`, `dn`, …) взяты из захвата трафика реального модема; на эталонных
страницах они проверяются тестами `tests/test_uhp_parser.py`.
"""

import re
from collections.abc import Sequence

from heimdall_server.uhp.html import Choice, FormFields, ParsedPage, UhpPageError, parse_page
from heimdall_server.uhp.models import (
    UhpConfigBank,
    UhpDemodulatorStatus,
    UhpInterface,
    UhpLogEntry,
    UhpModulatorStatus,
    UhpOverview,
    UhpProfileConfig,
    UhpProfileModulator,
    UhpProfileRx,
    UhpProfileSlot,
    UhpProfileTx,
    UhpReturnChannel,
    UhpRfInterface,
    UhpRoute,
    UhpSiteSetup,
    UhpUnitState,
)

INTERFACE_NAMES = ("Ethernet", "Demodulator-1", "Demodulator-2", "Modulator")
ROUTE_KINDS = {"A": "ip_address", "M": "tx_map", "V": "svlan_rx"}


def _search(pattern: str, text: str, what: str) -> str:
    match = re.search(pattern, text)
    if match is None:
        raise UhpPageError(f"На странице нет поля «{what}»")
    return match.group(1).strip()


def _optional(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text)
    return match.group(1).strip() if match else None


def _on_off(pattern: str, text: str, what: str) -> bool:
    return _search(pattern + r"\s*(ON|OFF)\b", text, what) == "ON"


def _int_or_none(raw: str | None) -> int | None:
    if raw is None:
        return None
    match = re.fullmatch(r"\s*(-?\d+)\s*(?:KHz|kHz)?\s*", raw)
    return int(match.group(1)) if match else None


def _float_or_none(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _dbm(info: str) -> float | None:
    """«Lvl: - 54.7 dBm» → −54.7. Прошивка отделяет знак пробелом."""
    match = re.search(r"([-+])?\s*(\d+(?:\.\d+)?)\s*dBm", info)
    if match is None:
        return None
    value = float(match.group(2))
    return -value if match.group(1) == "-" else value


# --- статус ---------------------------------------------------------------------------------


def parse_overview(html: str) -> UhpOverview:
    page = parse_page(html)
    text = page.text
    interfaces = []
    for name in INTERFACE_NAMES:
        for row in page.rows_starting_with(name):
            cells = [cell.text for cell in row] + [""] * 6
            interfaces.append(
                UhpInterface(
                    name=name,
                    state=cells[1],
                    info=cells[2],
                    tx_rate_bps=_int_or_none(cells[3]),
                    rx_rate_bps=_int_or_none(cells[4]),
                    rx_errors=_int_or_none(cells[5]),
                )
            )
    profile = re.search(r"Profile:\s*([A-Za-z]+)(?:\s+during\s+(\+?[\d:]+))?", text)
    return UhpOverview(
        serial_number=_search(r"SN:\s*(\d+)", text, "SN"),
        # UHP-20X и CEL-20X — одна платформа с одним веб-интерфейсом.
        model=_search(r"SW:\s*((?:UHP|CEL)-[A-Za-z0-9-]+)", text, "SW"),
        software_version=_search(r"Ver:\s*(\d[\w.]*)", text, "Ver"),
        cpu_load_percent=_int_or_none(_optional(r"CPU load:\s*(\d+)\s*%", text)),
        temperature_c=_int_or_none(_optional(r"Temp:\s*(-?\d+)\s*C", text)),
        profile_state=profile.group(1) if profile else None,
        profile_uptime=profile.group(2) if profile else None,
        interfaces=interfaces,
    )


def parse_unit_state(html: str) -> UhpUnitState:
    pre = parse_page(html).pre
    return UhpUnitState(
        mode=_search(r"Mode:\s*(.+?)\s+State:", pre, "Mode"),
        # До конца строки: у станции бывает «No RX».
        state=_search(r"(?m)State:[ \t]*(\S.*?)[ \t]*$", pre, "State"),
        inroute=_optional(r"Inroute:\s*(\S+)", pre),
    )


def _table_after(pre: str, header_word: str) -> list[str] | None:
    """Ячейки строки псевдотаблицы, идущей сразу за строкой заголовка с `header_word`."""
    lines = pre.splitlines()
    for index, line in enumerate(lines[:-1]):
        if header_word in line:
            return [cell.strip() for cell in lines[index + 1].strip().strip("|").split("|")]
    return None


def parse_demodulator_status(html: str) -> UhpDemodulatorStatus:
    pre = parse_page(html).pre
    row = _table_after(pre, "InLvl") or []
    row += [""] * 7
    modcod = row[2] if row[2] and set(row[2]) != {"-"} else None
    return UhpDemodulatorStatus(
        is_up=_search(r"interface is (\w+)", pre, "interface") == "UP",
        # 3.5: «LNB-pwr: ON/OFF», 3.8 в режимах DAMA: «LNB-pwr: 18V».
        lnb_power=_search(r"LNB-pwr:\s*(\S+)", pre, "LNB-pwr") != "OFF",
        ref_10mhz=_on_off(r"T10M:", pre, "T10M"),
        search_bw_khz=_int_or_none(_optional(r"SearchBW:\s*(\d+)", pre)),
        lo_khz=int(_search(r"\bLO:\s*(\d+)", pre, "LO")),
        if_frequency_khz=int(_search(r"\bFrq:\s*(\d+)", pre, "Frq")),
        symbol_rate_ksps=int(_search(r"\bSR:\s*(\d+)", pre, "SR")),
        input=_search(r"Input:\s*(RX-\d)", pre, "Input"),
        spectral_inversion=_on_off(r"SpI:", pre, "SpI"),
        input_level_dbm=_float_or_none(row[0]),
        modcod=modcod,
        cn_db=_float_or_none(row[4]),
        rx_offset_khz=_int_or_none(row[5]),
    )


def parse_modulator_status(html: str) -> UhpModulatorStatus:
    pre = parse_page(html).pre
    rolloff = _optional(r"Rolloff:\s*(\d+)%", pre)
    pilots = _optional(r"Pilots:\s*(ON|OFF)", pre)
    return UhpModulatorStatus(
        is_up=_search(r"interface is (\w+)", pre, "interface") == "UP",
        if_frequency_khz=int(_search(r"\bFreq:\s*(\d+)", pre, "Freq")),
        lo_khz=int(_search(r"\bLO:\s*(\d+)", pre, "LO")),
        symbol_rate_ksps=int(_search(r"\bSR:\s*(\d+)", pre, "SR")),
        set_level_dbm=_float_or_none(_optional(r"SetLvl:\s*(-?[\d.]+)", pre)),
        output_level_dbm=_float_or_none(_optional(r"OutLvl:\s*(-?[\d.]+)", pre)),
        tx_on=_on_off(r"\bTX:", pre, "TX"),
        buc_power_24v=_on_off(r"24V:", pre, "24V"),
        ref_10mhz=_on_off(r"10M:", pre, "10M"),
        mode=_optional(r"\bMode:\s*(\S+)", pre),
        modcod=_optional(r"MODCOD:\s*(.+?)\s{2,}", pre),
        rolloff_percent=int(rolloff) if rolloff else None,
        pilots=None if pilots is None else pilots == "ON",
    )


# --- настройки ------------------------------------------------------------------------------


def _choice_label(fields: FormFields, name: str) -> str | None:
    choice = fields.choice(name)
    return choice.label if choice else None


def _coordinate(fields: FormFields, degrees: str, minutes: str, hemisphere: str) -> str:
    side = _choice_label(fields, hemisphere) or "?"
    return f"{fields.text(degrees)}°{fields.text(minutes)}' {side}"


def parse_site_setup(html: str) -> UhpSiteSetup:
    fields = parse_page(html).fields
    lnb_power = fields.flag("dn")  # одна ячейка на Rx1 и Rx2 (rowspan=2)
    return UhpSiteSetup(
        site_name=fields.text("td"),
        latitude=_coordinate(fields, "du", "dv", "dw"),
        longitude=_coordinate(fields, "dx", "dy", "dz"),
        rx1=UhpRfInterface(
            lo_khz=fields.integer("df"),
            power=lnb_power,
            ref_10mhz=fields.flag("do"),
            spectral_inversion=fields.flag("dp"),
            frequency_adjust_khz=fields.integer("dr"),
        ),
        rx2=UhpRfInterface(
            lo_khz=fields.integer("de"),
            power=lnb_power,
            ref_10mhz=False,  # у Rx2 своей опорной 10 МГц нет
            spectral_inversion=fields.flag("dm"),
            frequency_adjust_khz=fields.integer("dq"),
        ),
        transmit=UhpRfInterface(
            lo_khz=fields.integer("dd"),
            power=fields.flag("dg"),
            ref_10mhz=fields.flag("dh"),
            spectral_inversion=fields.flag("di"),
            frequency_adjust_khz=fields.integer("dk"),
        ),
        carrier_search_bw_khz=fields.integer("dt"),
    )


def parse_profiles(html: str) -> list[UhpProfileSlot]:
    slots = []
    for row in parse_page(html).rows:
        if len(row) < 7 or not row[0].text.isdigit():
            continue
        slots.append(
            UhpProfileSlot(
                number=int(row[0].text),
                mode=row[1].text,
                valid=row[2].text == "+",
                autorun=any(row[3].checkboxes.values()),
                title=row[4].text,
                running=row[5].text == "*",
                runs=_int_or_none(row[6].text),
            )
        )
    if not slots:
        raise UhpPageError("На странице нет таблицы профилей")
    return slots


def _profile_number(page: ParsedPage) -> int:
    return page.fields.integer("da")


def parse_profile_mode(basic_html: str) -> str:
    """Режим профиля по вкладке Basic: от него зависит, какие ещё вкладки у профиля есть."""
    return _choice_label(parse_page(basic_html).fields, "dd") or "none"


def _rolloff(fields: FormFields, name: str) -> int | None:
    rolloff = _choice_label(fields, name)
    return int(rolloff.rstrip("%")) if rolloff else None


def _level_dbm(fields: FormFields, whole: str, tenths: str) -> float:
    # Уровень вводится двумя полями: целые и десятые доли «−dBm».
    return -(fields.integer(whole) + fields.integer(tenths) / 10)


def parse_profile_tx(html: str) -> UhpProfileTx:
    tx = parse_page(html).fields
    return UhpProfileTx(
        frequency_khz=tx.integer("db"),
        symbol_rate_ksps=tx.integer("dc"),
        modcod=_choice_label(tx, "de"),
        pilots=tx.flag("dg"),
        rolloff_percent=_rolloff(tx, "df"),
    )


def parse_profile_modulator(html: str) -> UhpProfileModulator:
    modulator = parse_page(html).fields
    return UhpProfileModulator(
        tx_on=modulator.flag("dd"), tx_level_dbm=_level_dbm(modulator, "db", "dc")
    )


def parse_return_channel(html: str) -> UhpReturnChannel:
    """Вкладка Return channel профиля DAMA hub (`/cq3?da=N&dA=0|1`)."""
    fields = parse_page(html).fields
    serial = fields.text("dg")
    return UhpReturnChannel(
        index=fields.integer("dA"),
        station_number=fields.integer("df"),
        serial_number=int(serial) if serial.isdigit() else 0,
        frequency_khz=fields.integer("db"),
        symbol_rate_ksps=fields.integer("dc"),
        rolloff_percent=_rolloff(fields, "dm"),
        tx_level_dbm=_level_dbm(fields, "di", "dj"),
        tx_mode_on=_choice_label(fields, "dk") == "ON",
    )


def parse_profile_tlc(html: str) -> bool:
    """Вкладка TLC (`/cl3?da=N`): включено ли автоматическое управление уровнем передачи."""
    return parse_page(html).fields.flag("dh")


def parse_profile_acm(html: str) -> bool:
    """Вкладка TDM ACM (`/ca3?da=N`): включён ли адаптивный выбор MODCOD."""
    return parse_page(html).fields.flag("db")


def parse_profile(
    basic_html: str,
    rx_html: str,
    tx_html: str | None = None,
    modulator_html: str | None = None,
    return_channel_htmls: Sequence[str] = (),
    tlc_html: str | None = None,
    acm_html: str | None = None,
) -> UhpProfileConfig:
    """Вкладки профиля. Каких-то нет в этом режиме (у DAMA station нет передачи) или их не
    читали (TLC и TDM ACM у старых снимков) — None."""
    basic = parse_page(basic_html)
    rx = parse_page(rx_html).fields

    lnb = rx.choice("dl")
    lnb_voltage = {"1": 13, "0": 18}.get(lnb.value) if isinstance(lnb, Choice) else None
    timeout = basic.fields.text("de")
    return UhpProfileConfig(
        number=_profile_number(basic),
        mode=_choice_label(basic.fields, "dd") or "none",
        valid=basic.fields.flag("db"),
        autorun=basic.fields.flag("dc"),
        timeout_s=int(timeout) if timeout.isdigit() else None,
        title=basic.fields.text("ta"),
        rx=UhpProfileRx(
            demodulator1_enabled=rx.flag("df"),
            input=_choice_label(rx, "dj") or "RX-1",
            frequency_khz=rx.integer("db"),
            symbol_rate_ksps=rx.integer("dc"),
            lnb_voltage=lnb_voltage,
        ),
        tx=parse_profile_tx(tx_html) if tx_html is not None else None,
        modulator=parse_profile_modulator(modulator_html) if modulator_html is not None else None,
        return_channels=[parse_return_channel(html) for html in return_channel_htmls],
        tlc_enabled=parse_profile_tlc(tlc_html) if tlc_html is not None else None,
        acm_enabled=parse_profile_acm(acm_html) if acm_html is not None else None,
    )


# Колонки Routing table по умолчанию (3.5.0.43). В 3.8 после Destination добавлена колонка RIP,
# поэтому номера колонок берутся из строки заголовка, если она есть.
ROUTE_COLUMNS = {"SVLAN": 4, "Prio/Pol": 5, "Title": 7}


def parse_routes(html: str) -> list[UhpRoute]:
    routes = []
    columns = dict(ROUTE_COLUMNS)
    for row in parse_page(html).rows:
        cells = [cell.text for cell in row] + [""] * 10
        type_code = cells[0]
        if len(type_code) != 1 or not type_code.isalpha():
            continue
        if cells[1] == "Vlan":  # заголовок «T» тоже одна буква, но за ним «Vlan»
            columns |= {name: cells.index(name) for name in ROUTE_COLUMNS if name in cells}
            continue
        kind = ROUTE_KINDS.get(type_code, "other")
        svlan: int | None = None
        if kind == "tx_map":
            svlan = _int_or_none(cells[columns["SVLAN"]])
        elif kind == "svlan_rx":
            svlan = _int_or_none(_optional(r"Svlan-(\d+)", cells[2]))
        routes.append(
            UhpRoute(
                kind=kind,
                type_code=type_code,
                vlan=None if cells[1] in ("", "-") else cells[1],
                network=cells[2],
                destination=cells[3] or None,
                svlan=svlan,
                priority=(cells[columns["Prio/Pol"]] or None) if kind == "tx_map" else None,
                title=cells[columns["Title"]],
            )
        )
    return routes


def parse_config_banks(html: str) -> list[UhpConfigBank]:
    banks = []
    for row in parse_page(html).rows:
        cells = [cell.text for cell in row] + [""] * 4
        if not cells[0].isdigit():
            continue
        empty = cells[1] == "Empty"
        banks.append(
            UhpConfigBank(
                bank=int(cells[0]),
                software_version=None if empty else cells[1] or None,
                sequence=None if empty else _int_or_none(cells[2]),
                save_time=None if empty else cells[3] or None,
            )
        )
    return banks


def parse_log(html: str) -> list[UhpLogEntry]:
    entries = []
    for line in parse_page(html).pre.splitlines():
        match = re.match(r"\s*(\+?\d+:\d\d:\d\d)\s+(.*\S)", line)
        if match:
            entries.append(UhpLogEntry(uptime=match.group(1), message=match.group(2)))
    return entries
