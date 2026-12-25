"""Разбор страниц модемов UHP в модели из `models.py`.

Имена полей форм (`df`, `dn`, …) взяты из захвата трафика реальных модемов; на эталонных
страницах они проверяются тестами `tests/test_uhp_parser.py`. Страницы разных прошивок
различаются (`variants.py`): колонки псевдотаблиц и таблиц ищутся по заголовкам, поля, которых у
прошивки нет, становятся None, а то, что у прошивок означает разное, берётся из варианта.
"""

import re
from collections.abc import Sequence

from heimdall_server.uhp.html import (
    Cell,
    Choice,
    FormFields,
    ParsedPage,
    UhpPageError,
    parse_page,
)
from heimdall_server.uhp.models import (
    UhpAllowedStation,
    UhpConfigBank,
    UhpDemodulatorStatus,
    UhpHubStation,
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
    UhpStationTable,
    UhpTdmaAcm,
    UhpTdmaChannel,
    UhpTdmaProtocol,
    UhpTdmaRf,
    UhpUnitState,
)
from heimdall_server.uhp.variants import (
    DEFAULT_VARIANT,
    UhpVariant,
    detect_variant,
    normalize_s2_modcod,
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


def _model(sw: str) -> str:
    """«UHP-20X Software» → «UHP-20X»; «UHP ACM S2 SCPC/Hub SW3» — как есть."""
    sw = re.sub(r"\s+Software$", "", sw)
    return sw[:40]  # столбец модели в справочнике — 40 символов


def _sw(text: str) -> str:
    return _search(r"SW:\s*(.+?)\s+Ver:", text, "SW")


def _version(text: str) -> str:
    # «3.5.0.43 (14.03.2019)», «3.0.28-D2 (14.08.2014)» — дата сборки не нужна.
    return _search(r"Ver:\s*(\d[\w.-]*)", text, "Ver")


def overview_variant(html: str) -> UhpVariant:
    """Вариант веб-интерфейса по странице Overview (`/ss40`)."""
    text = parse_page(html).text
    return detect_variant(_sw(text), _version(text))


def parse_overview(html: str) -> UhpOverview:
    page = parse_page(html)
    text = page.text
    sw, version = _sw(text), _version(text)
    variant = detect_variant(sw, version)
    # Строки, названные у прошивки иначе: у 3.0 «Demodulator» — это Demodulator-1.
    shown_as = {name: alias for alias, name in variant.interface_aliases.items()}
    interfaces = []
    for name in INTERFACE_NAMES:
        rows = page.rows_starting_with(name)
        if name in shown_as:
            rows += page.rows_starting_with(shown_as[name])
        for row in rows:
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
        model=_model(sw),
        software_version=version,
        variant=variant.key,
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
        # 0 — центр ещё не дал станции номер.
        station_number=_int_or_none(_optional(r"(?m)^Number:\s*(\d+)", pre)) or None,
    )


def parse_hub_stations(html: str) -> list[UhpHubStation]:
    """Network → Stations центра (`/ss24`): псевдотаблица в <PRE>, колонки разделены «|».

    Секции ищутся по заголовкам. BdRX — первое значение своей секции, «-» значит, что станцию не
    принимают, состояние — первое значение последней секции.
    """
    lines = [_pre_cells(line) for line in parse_page(html).pre.splitlines()]
    header = next((cells for cells in lines if cells[0] == "Stn"), None)
    if header is None:
        return []
    burst = next((i for i, cell in enumerate(header) if cell.startswith("BdRX")), None)
    if burst is None:
        return []
    stations = []
    for cells in lines:
        if len(cells) != len(header) or not cells[0].isdigit():
            continue
        burst_values = cells[burst].split()
        state_values = cells[-1].split()
        stations.append(
            UhpHubStation(
                number=int(cells[0]),
                state=state_values[0] if state_values else "",
                cn_db=_float_or_none(burst_values[0]) if burst_values else None,
            )
        )
    return stations


def parse_station_table(html: str) -> UhpStationTable:
    """Таблица разрешённых станций `/cc24`: размер dk, колонки N, On и SN."""
    page = parse_page(html)
    size = page.fields.integer("dk")
    header = next(
        (i for i, row in enumerate(page.rows) if [c.text for c in row[:3]] == ["N", "On", "SN"]),
        None,
    )
    if header is None or size < 0:
        raise UhpPageError("Нет таблицы Network → Stations")
    stations = []
    for row in page.rows[header + 1 :]:
        if len(row) < 3 or not row[0].text.isdigit() or row[1].text not in ("+", "-", ""):
            continue
        serial = _int_or_none(row[2].text)
        stations.append(
            UhpAllowedStation(
                number=int(row[0].text), enabled=row[1].text == "+", serial_number=serial or None
            )
        )
    return UhpStationTable(size=size, stations=stations)


def _pre_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _pre_table(pre: str, header_word: str) -> dict[str, str]:
    """Псевдотаблица в <PRE>: заголовок колонки → значение из строки под строкой заголовка с
    `header_word`. Колонки у прошивок разные (3.5: «MODCOD», 3.0: «State», «Mod.», «LDPC»),
    поэтому значения берутся по заголовкам, а не по номерам колонок."""
    lines = pre.splitlines()
    for index, line in enumerate(lines[:-1]):
        if header_word in line:
            return dict(zip(_pre_cells(line), _pre_cells(lines[index + 1]), strict=False))
    return {}


def _shown(value: str | None) -> str | None:
    """Пусто или прочерки «-----» — значения нет."""
    return value if value and set(value) != {"-"} else None


def _demodulator_modcod(table: dict[str, str]) -> str | None:
    if "MODCOD" in table:
        return _shown(table["MODCOD"])
    # 3.0: модуляция и кодовая скорость в разных колонках, тип кадра не показан.
    modulation, rate = _shown(table.get("Mod.")), _shown(table.get("LDPC"))
    return f"{modulation} {rate}" if modulation and rate else None


def _status_int(pattern: str, pre: str) -> int | None:
    """Число из строки настроек на странице состояния; нет поля или прочерки — None.

    На живых модемах РМ № 1 (ПО 3.0) страница бывала без строки «LO:» — видимо, когда интерфейс
    выключен или профиль не запущен. Такое состояние — не ошибка разбора: поля просто нет.
    """
    raw = _optional(pattern, pre)
    return int(raw) if raw is not None and re.fullmatch(r"-?\d+", raw) else None


def _status_flag(pattern: str, pre: str) -> bool:
    """ON/OFF на странице состояния; поля нет — выключено."""
    return _optional(pattern + r"\s*(ON|OFF)\b", pre) == "ON"


def _interface_up(pre: str) -> bool:
    return _search(r"interface\s+is\s+(\w+)", pre, "interface").upper() == "UP"


def parse_demodulator_status(html: str) -> UhpDemodulatorStatus:
    pre = parse_page(html).pre
    table = _pre_table(pre, "InLvl")
    # 3.5: «LNB-pwr: ON/OFF», 3.8 в режимах DAMA: «LNB-pwr: 18V».
    lnb = _optional(r"LNB-pwr:\s*(\S+)", pre)
    return UhpDemodulatorStatus(
        is_up=_interface_up(pre),
        lnb_power=lnb is not None and lnb != "OFF",
        ref_10mhz=_status_flag(r"T10M:", pre),
        search_bw_khz=_int_or_none(_optional(r"SearchBW:\s*(\d+)", pre)),
        lo_khz=_status_int(r"(?i)\bLO\s*:\s*(-?\d+)", pre),
        if_frequency_khz=_status_int(r"(?i)\bFrq\s*:\s*(-?\d+)", pre),
        symbol_rate_ksps=_status_int(r"\bSR\s*:\s*(\d+)", pre),
        # У прошивки 3.0 один вход приёма: строки «Input:» нет.
        input=_optional(r"Input:\s*(RX-\d)", pre),
        spectral_inversion=_status_flag(r"SpI:", pre),
        input_level_dbm=_float_or_none(table.get("InLvl")),  # «NoSig» — None
        modcod=_demodulator_modcod(table),
        cn_db=_float_or_none(table.get("C/N")),
        rx_offset_khz=_int_or_none(table.get("RX-offset")),
    )


def _modulator_modcod(pre: str) -> str | None:
    if modcod := _optional(r"MODCOD:\s*(.+?)\s{2,}", pre):
        return modcod
    # 3.0: «Modulation: 8PSK  FEC: 3/4» — тип кадра на странице не показан.
    modulation = _optional(r"Modulation:\s*(\S+)", pre)
    rate = _optional(r"FEC:\s*(\S+)", pre)
    return f"{modulation} {rate}" if modulation and rate else None


def parse_modulator_status(html: str) -> UhpModulatorStatus:
    pre = parse_page(html).pre
    rolloff = _optional(r"Rolloff:\s*(\d+)%", pre)
    pilots = _optional(r"Pilots:\s*(ON|OFF)", pre)
    tx = _optional(r"\bTX:\s*(ON|OFF)\b", pre)
    return UhpModulatorStatus(
        is_up=_interface_up(pre),
        if_frequency_khz=_status_int(r"(?i)\bFreq\s*:\s*(-?\d+)", pre),
        lo_khz=_status_int(r"(?i)\bLO\s*:\s*(-?\d+)", pre),
        symbol_rate_ksps=_status_int(r"\bSR\s*:\s*(\d+)", pre),
        set_level_dbm=_float_or_none(_optional(r"SetLvl:\s*(-?[\d.]+)", pre)),
        output_level_dbm=_float_or_none(_optional(r"OutLvl:\s*(-?[\d.]+)", pre)),
        tx_on=tx == "ON",
        tx_reported=tx is not None,
        buc_power_24v=_status_flag(r"24V:", pre),
        ref_10mhz=_status_flag(r"10M:", pre),
        mode=_optional(r"\bMode:\s*(\S+)", pre),
        modcod=_modulator_modcod(pre),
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


def parse_site_setup(html: str, variant: UhpVariant = DEFAULT_VARIANT) -> UhpSiteSetup:
    """У прошивки без Rx2 (3.0) вместо Rx1 одна строка Receive с теми же полями; поле `dq` у
    неё — подстройка частоты приёма TDMA, а не Rx2, поэтому без Rx2 оно не читается."""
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
        )
        if variant.site_has_rx2
        else None,
        transmit=UhpRfInterface(
            lo_khz=fields.integer("dd"),
            power=fields.flag("dg"),
            ref_10mhz=fields.flag("dh"),
            spectral_inversion=fields.flag("di"),
            frequency_adjust_khz=fields.integer("dk"),
        ),
        carrier_search_bw_khz=fields.integer("dt"),
    )


# Колонки таблицы Profiles у 3.5. У 3.0 после Autorun есть ещё «Check», поэтому номера колонок
# берутся из строки заголовка.
PROFILE_COLUMNS = {"Num": 0, "Mode": 1, "Valid": 2, "Autorun": 3, "Title": 4, "Run": 5, "Runs": 6}


def _marked(cell: Cell) -> bool:
    """Отметка в таблице: флажок (Autorun у 3.5) или «+» текстом (Valid; Autorun у 3.0)."""
    return any(cell.checkboxes.values()) or cell.text == "+"


def parse_profiles(html: str) -> list[UhpProfileSlot]:
    slots = []
    columns = dict(PROFILE_COLUMNS)
    for row in parse_page(html).rows:
        texts = [cell.text for cell in row]
        if texts[:2] == ["Num", "Mode"]:
            columns |= {name: texts.index(name) for name in PROFILE_COLUMNS if name in texts}
            continue
        if len(row) <= max(columns.values()) or not texts[0].isdigit():
            continue
        cells = {name: row[index] for name, index in columns.items()}
        slots.append(
            UhpProfileSlot(
                number=int(cells["Num"].text),
                mode=cells["Mode"].text,
                valid=_marked(cells["Valid"]),
                autorun=_marked(cells["Autorun"]),
                title=cells["Title"].text,
                running=cells["Run"].text == "*",
                runs=_int_or_none(cells["Runs"].text),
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


def parse_profile_tx(html: str, variant: UhpVariant = DEFAULT_VARIANT) -> UhpProfileTx:
    tx = parse_page(html).fields
    if variant.tx_modcod == "s2_mode_fec":
        # 3.0: тип кадра S2-mode (`dd`) и FEC/MODCOD (`de`) отдельно; Pilots и Rolloff нет.
        return UhpProfileTx(
            frequency_khz=tx.integer("db"),
            symbol_rate_ksps=tx.integer("dc"),
            modcod=normalize_s2_modcod(_choice_label(tx, "dd"), _choice_label(tx, "de")),
            pilots=None,
            rolloff_percent=None,
        )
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
    tx_mode = _choice_label(fields, "dk")
    return UhpReturnChannel(
        index=fields.integer("dA"),
        station_number=fields.integer("df"),
        serial_number=int(serial) if serial.isdigit() else 0,
        frequency_khz=fields.integer("db"),
        symbol_rate_ksps=fields.integer("dc"),
        rolloff_percent=_rolloff(fields, "dm"),
        tx_level_dbm=_level_dbm(fields, "di", "dj"),
        tx_mode_on=tx_mode == "ON",
        tx_mode=tx_mode,
    )


def parse_profile_tlc(html: str) -> bool:
    """Вкладка TLC (`/cl3?da=N`): включено ли автоматическое управление уровнем передачи."""
    return parse_page(html).fields.flag("dh")


def parse_profile_acm(html: str) -> bool:
    """Вкладка TDM ACM (`/ca3?da=N`): включён ли адаптивный выбор MODCOD."""
    return parse_page(html).fields.flag("db")


def _number_field(fields: FormFields, name: str) -> str | None:
    """Текст поля, которого у режима может не быть (Desired C/N есть только у центра)."""
    value = fields.values.get(name)
    return value.strip() if isinstance(value, str) else None


def parse_tlc_levels(html: str) -> tuple[int | None, float | None, float | None]:
    """Вкладка TLC: Max TLC TX level и Desired C/N на стороне центра и на стороне станций."""
    fields = parse_page(html).fields
    return (
        _int_or_none(_number_field(fields, "di")),
        _float_or_none(_number_field(fields, "td")),
        _float_or_none(_number_field(fields, "te")),
    )


# Поля таблицы каналов TDMA RF, по строкам 1–16. Галка канала 1 на модеме не отключается: у неё нет
# имени и она всегда отмечена.
TDMA_CHANNEL_ON = (None, *"dg dh di dj dk dl dm dn do dp dq dr ds dt du".split())
TDMA_CHANNEL_RX = "dv dw dx dy dz dA dB dC dD dE dF dG dH dI dJ dK".split()
TDMA_CHANNEL_TX = "dL dM dN dO dP dQ dR dS dT dU dV dW dX dY d0 d1".split()


def parse_tdma_rf(html: str) -> UhpTdmaRf:
    fields = parse_page(html).fields
    return UhpTdmaRf(
        symbol_rate_ksps=fields.integer("db"),
        modcod=_choice_label(fields, "dc"),
        channels=[
            UhpTdmaChannel(
                number=number,
                enabled=on is None or fields.flag(on),
                rx_khz=fields.integer(rx),
                tx_khz=fields.integer(tx),
            )
            for number, (on, rx, tx) in enumerate(
                zip(TDMA_CHANNEL_ON, TDMA_CHANNEL_RX, TDMA_CHANNEL_TX, strict=True), start=1
            )
        ],
    )


def parse_tdma_protocol(html: str) -> UhpTdmaProtocol:
    fields = parse_page(html).fields
    return UhpTdmaProtocol(
        inroute_number=fields.integer("de"),
        frame_length=fields.integer("db"),
        slot_size=fields.integer("dc"),
        stations=fields.integer("dd"),
        do_not_check_stations=fields.flag("dg"),
    )


def parse_tdma_acm(html: str) -> UhpTdmaAcm:
    """Строка таблицы — галка Active в первой ячейке и подпись MODCOD во второй."""
    page = parse_page(html)
    return UhpTdmaAcm(
        enabled=page.fields.flag("db"),
        active_modcods=[
            row[1].text
            for row in page.rows
            if len(row) > 1 and any(row[0].checkboxes.values()) and row[1].text
        ],
    )


def parse_profile(
    basic_html: str,
    rx_html: str,
    tx_html: str | None = None,
    modulator_html: str | None = None,
    return_channel_htmls: Sequence[str] = (),
    tlc_html: str | None = None,
    acm_html: str | None = None,
    variant: UhpVariant = DEFAULT_VARIANT,
    tdma_rf_html: str | None = None,
    tdma_protocol_html: str | None = None,
    tdma_acm_html: str | None = None,
) -> UhpProfileConfig:
    """Вкладки профиля. Каких-то нет в этом режиме (у DAMA station нет передачи) или их не
    читали (TLC и TDM ACM у старых снимков) — None. Выбора входа RX-1/RX-2 и напряжения LNB в
    TDM/SCPC RX у прошивки 3.0 нет — тоже None."""
    basic = parse_page(basic_html)
    rx = parse_page(rx_html).fields

    lnb_voltage = None
    if variant.rx_lnb_voltage_select:
        lnb = rx.choice("dl")
        lnb_voltage = {"1": 13, "0": 18}.get(lnb.value) if isinstance(lnb, Choice) else None
    timeout = basic.fields.text("de")
    tlc_max, cn_hub, cn_stations = parse_tlc_levels(tlc_html) if tlc_html else (None, None, None)
    return UhpProfileConfig(
        number=_profile_number(basic),
        mode=_choice_label(basic.fields, "dd") or "none",
        valid=basic.fields.flag("db"),
        autorun=basic.fields.flag("dc"),
        timeout_s=int(timeout) if timeout.isdigit() else None,
        title=basic.fields.text("ta"),
        rx=UhpProfileRx(
            demodulator1_enabled=rx.flag("df"),
            input=(_choice_label(rx, "dj") or "RX-1") if variant.rx_input_select else None,
            frequency_khz=rx.integer("db"),
            symbol_rate_ksps=rx.integer("dc"),
            lnb_voltage=lnb_voltage,
        ),
        tx=parse_profile_tx(tx_html, variant) if tx_html is not None else None,
        modulator=parse_profile_modulator(modulator_html) if modulator_html is not None else None,
        return_channels=[parse_return_channel(html) for html in return_channel_htmls],
        tlc_enabled=parse_profile_tlc(tlc_html) if tlc_html is not None else None,
        acm_enabled=parse_profile_acm(acm_html) if acm_html is not None else None,
        tlc_max_level_db=tlc_max,
        tlc_desired_cn_hub_db=cn_hub,
        tlc_desired_cn_stations_db=cn_stations,
        tdma_rf=parse_tdma_rf(tdma_rf_html) if tdma_rf_html is not None else None,
        tdma_protocol=(
            parse_tdma_protocol(tdma_protocol_html) if tdma_protocol_html is not None else None
        ),
        tdma_acm=parse_tdma_acm(tdma_acm_html) if tdma_acm_html is not None else None,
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
