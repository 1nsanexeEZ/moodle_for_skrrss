"""HTML-страницы эмулятора в разметке прошивки UHP-20X 3.5.0.43.

Структура страниц и имена полей повторяют захват трафика реального модема: тот же парсер
Heimdall читает и модем, и эмулятор. Формы маршрутов (Add TX map / Add SVLAN RX) в захвате
не открывались, поэтому их разметка своя и помечена «эмулятор».
"""

from html import escape

from heimdall_server.uhp.emulator.state import (
    MODCODS,
    MODES,
    EmulatedModem,
    Profile,
    RfInterface,
    if_frequency,
)

TITLE = "UHP-UHP"
TDMA_SEARCH = {0: "6", 1: "12", 2: "24", 3: "40"}

STYLE_PAGE = (
    "body{background-color:#f9f9f9;font-family:arial,sans-serif;font-size:14px;margin:8px;"
    "text-align:center}table{margin:0 auto;border-collapse:collapse}td,th{padding:2px 6px}"
    "pre{text-align:left;display:inline-block}a{color:#333}"
    ".green{background-color:#92cf50}.red{background-color:#fe5e37;color:#fff}"
    ".gray{background-color:#ddd}.yellow{background-color:#fcb940}"
    ".emu{color:#888;font-size:11px}"
)
STYLE_HEADER = (
    "body{background-color:#f9f9f9;font-family:arial,sans-serif;font-size:14px;margin:3px}"
    "p{display:inline;color:#ec0b8d;padding-right:6px}h3{font-size:14px;font-weight:normal;"
    "display:inline-block;margin:2px;padding:2px 6px;background:#eee;color:#666}"
    "h3.green{background-color:#92cf50;color:#000}h3.red{background-color:#fe5e37;color:#fff}"
    "h3.yellow{background-color:#fcb940;color:#000}.st1 h3{background:none}"
)
STYLE_MENU = (
    "body{background-color:#f9f9f9;font-family:arial,sans-serif;font-size:14px;margin:20px 0}"
    "a{color:#333;text-decoration:none}a:hover{color:#ec0b8d}ul,li{list-style-type:none;"
    "padding:0}li{margin:5px 0 5px 20px}"
)


def _document(body: str, css: str = "ls.css", refresh: str | None = None) -> str:
    script = (
        '<script type="text/javascript">pg_refresh=setTimeout( function () '
        f"{{window.location.replace('{refresh}')}},10000)</script>"
        if refresh
        else ""
    )
    return (
        '<!DOCTYPE html><html><head><meta http-equiv=X-UA-Compatible content="IE=edge" />'
        f"<meta charset='utf-8' /><link rel=stylesheet type=text/css href={css} >"
        f"<title>{TITLE}</title>{script}</head><body>{body}</BODY></HTML>"
    )


def _text(name: str, value: object, size: int = 8) -> str:
    return f'<INPUT name={name} type=text size={size} maxlen={size} value="{escape(str(value))}"  >'


def _checkbox(name: str, checked: bool) -> str:
    return f"<INPUT name={name} type=checkbox value=1  {' checked' if checked else ''}>"


def _select(name: str, options: dict[int, str], selected: int) -> str:
    items = "".join(
        f"<OPTION value={value} {' selected' if value == selected else ''}>{label}</OPTION>"
        for value, label in options.items()
    )
    return f"<SELECT name={name}  >{items}</SELECT>"


def _on_off(value: bool) -> str:
    return "ON " if value else "OFF"


def _level(value: float) -> str:
    """Уровень в стиле прошивки: «- 54.7»."""
    return f"{'- ' if value < 0 else ''}{abs(value):.1f}"


# --- каркас и меню --------------------------------------------------------------------------


def index_page() -> str:
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8' /><title>UHP-UHP</title></head>"
        "<frameset rows='72,*' border=0><frame src='h?' name=hd scrolling=no>"
        "<frameset cols='230,*' border=0><frame src='m?' name=mnu><frame src='ss40' name=mn>"
        "</frameset></frameset></html>"
    )


def header_page(modem: EmulatedModem) -> str:
    profile = modem.running_profile()
    reception = modem.reception()
    dem = "green" if reception.locked else ("red" if modem.scpc_profile() else "")
    mod = "green" if modem.modulator_up() else ""
    profile_name = (
        f"{profile.number}-{MODES[profile.mode]} ({escape(profile.title):11})"
        if profile
        else "none"
    )
    profile_link = profile.number if profile else 1
    body = (
        "<DIV class=st0 style='width:900px'><DIV class=st2 style='float:right'>"
        f"<H3 class={dem}><A href=ss33 target=mn>DEM1</A></H3><H3><A href=ss33 target=mn>DEM2"
        f"</A></H3><BR><H3 class={mod}><A href=ss32 target=mn>MOD</A></H3>"
        "<H3><A href=ss37 target=mn>NET</A></H3></DIV>"
        f"<DIV class=st1><P>Name</P><H3>{escape(modem.config.site.name)}</H3><P>Uptime</P>"
        f"<H3>{modem.uptime}      </H3><P>Profile</P><H3><A href=cb3?da={profile_link} "
        f"target=mn>{profile_name}</A></H3><P>State</P>"
        f"<H3>{'Operation' if profile else 'Idle'}</H3>"
        "<span class=emu>&nbsp;эмулятор Heimdall</span></DIV></DIV>"
    )
    return _document(body, css="ly.css")


MENU_ITEMS = (
    ("ss40", "Overview"),
    ("cc2", "Site setup"),
    ("cc3", "Profiles"),
    ("cc4", "IP routing"),
    ("ss37", "Network overview"),
    ("ss33", "Demodulator"),
    ("ss32", "Modulator"),
    ("ss52", "Log"),
    ("cc1", "Save/load"),
)


def menu_page(modem: EmulatedModem, saved_note: bool = False) -> str:
    items = "".join(f"<LI><a href={path} target=mn> {label}</a>" for path, label in MENU_ITEMS)
    note = "<LI><B>Config saved</B>" if saved_note else ""
    body = (
        f"<UL>{items}<LI><B></B><BR><LI><a href=z> Save config</a>{note}<BR><BR>"
        f"<a href =telnet://{modem.management_ip}><U>Telnet session</U></A><BR>"
        "<LI class=emu>эмулятор Heimdall</UL>"
    )
    return _document(body, css="li.css")


# --- статус ---------------------------------------------------------------------------------


def overview_page(modem: EmulatedModem) -> str:
    reception = modem.reception()
    profile = modem.scpc_profile()
    running = modem.running_profile()
    dem_state = (
        (("Up", "green") if reception.locked else ("Down", "red"))
        if profile and profile.dem1_enabled
        else ("Disabled", "gray")
    )
    mod_up = modem.modulator_up()
    tx_level = profile.tx_level_dbm if profile else 0.0
    modem.track("Demodulator-1", reception.locked, f" CN={reception.cn_db:.1f}")
    modem.track("Modulator", mod_up)
    profile_text = f"UP during {modem.uptime}       (1 runs)" if running else "DOWN"
    body = (
        "<table width=750><tr><td><a href=ss40>Refresh</a>"
        f"<td>SN: <B>{modem.serial_number}<td><A href=cc41>SW:</A> <B>UHP-20X Software"
        "<TD>Ver: <B>3.5.0.43 (14.03.2019)</TABLE><TABLE width=750><TR><TD>CPU load: <B>3 %"
        f"<TD>Buffers: <B>2 %<TD>Temp: <B>45 C<TD>Profile: <B>{profile_text}</TABLE>"
        "<TABLE width=750><tr><tr><th>Interface<th>State<th>Info<th>TX rate (bps)"
        "<th>RX rate (bps)<th>RX errors"
        "<tr><td><a href=ss34.htm>Ethernet</a><td class=green>Up<TD>Link: <B>Eth1:1G/FD "
        "Eth2:No link<td><B>3564<td><B>2936<td><B>0"
        f"<tr><td><a href=ss33.htm>Demodulator-1</a><td class={dem_state[1]}>{dem_state[0]}"
        f"<TD>Lvl: <B>{_level(reception.level_dbm)} dBm<td><B>-"
        f"<td><B>{600 if reception.locked else 0}<td><B>0"
        "<tr><td><a href=ss27.htm>Demodulator-2</a><td class=gray>Disabled<TD>Lvl: <B>- 0.0 dBm"
        "<td><B>-<td><B>0<td><B>0"
        f"<tr><td><a href=ss32.htm>Modulator</a><td class={'green' if mod_up else 'red'}>"
        f"{'Up' if mod_up else 'Down'}<TD><A href=cm3?da=1>Tx Lvl:</A> <B>{_level(tx_level)} "
        f"dBm<td><B>{150 if mod_up else 0}<td><B>-<td><B>-</TABLE><BR><BR><TABLE width=750>"
        "</TABLE>"
    )
    return _document(body, refresh="/ss40?dJ=1")


def unit_page(modem: EmulatedModem) -> str:
    profile = modem.running_profile()
    mode = MODES[profile.mode] if profile else "none"
    state = "Operation" if profile else "Idle"
    body = (
        "<PRE>--------------------------- Unit state ---------------------------\n"
        f"Mode: {mode}   State: {state}\n"
        "------------------------- Identification -------------------------\n"
        "Inroute: 0\n"
    )
    return _document(body, refresh="/ss37?dJ=1")


def _shown_profile(modem: EmulatedModem) -> Profile:
    return modem.running_profile() or modem.config.profile(1)


def demodulator_page(modem: EmulatedModem) -> str:
    profile = _shown_profile(modem)
    rx1 = modem.config.site.rx1
    reception = modem.reception()
    modem.track("Demodulator-1", reception.locked, f" CN={reception.cn_db:.1f}")
    frq = if_frequency(profile.rx_frequency_khz, rx1.lo_khz)
    modcod = reception.modcod or "-" * 16
    offset = f"{reception.offset_khz}  KHz" if reception.locked else "-     KHz"
    body = (
        f"<PRE>Demodulator-1 interface is {'UP' if reception.locked else 'DOWN'}\n"
        "Last U->D: never             U->D transitions: 0\n"
        "Last D->U: never             Counters cleared: never          \n"
        "-------------------------------- Outdoor Unit --------------------------------\n"
        f"| LNB-pwr: {_on_off(rx1.power)}    T10M: {_on_off(rx1.ref_10mhz)}      Offset: 0    "
        f"KHz      SearchBW: {modem.config.site.search_bw_khz:<4} KHz    |\n"
        f"| LO: {rx1.lo_khz:<11} Frq: {frq:<9} SR: {profile.rx_symbol_rate:<10} "
        f"Input:  RX-{profile.dem1_input + 1}      SpI:  {_on_off(rx1.spectral_inversion)}  |\n"
        "----------------------------- Demodulator state ------------------------------\n"
        "| InLvl | SpI |      MODCOD      | SRoff  | C/N  | RX-offset |   FixOffset   |\n"
        f"| {reception.level_dbm:.1f} | OFF | {modcod:<16} | -----  | {reception.cn_db:.1f}  | "
        f"{offset} |   0     KHz   |\n"
        "------------------------------- Data received --------------------------------\n"
        f"Rate/bps: {600 if reception.locked else 0}\n"
    )
    return _document(body, refresh="/ss33?dJ=1")


def _bit_rate(profile: Profile) -> int:
    label = MODCODS.get(profile.modcod, "SF QPSK 1/2").split()
    bits = {"QPSK": 2, "8PSK": 3, "16APSK": 4, "32APSK": 5}.get(label[1], 2)
    numerator, denominator = (int(part) for part in label[2].split("/"))
    return int(profile.tx_symbol_rate * bits * numerator / denominator * 0.847)


def modulator_page(modem: EmulatedModem) -> str:
    profile = _shown_profile(modem)
    transmit = modem.config.site.transmit
    is_up = modem.modulator_up()
    modem.track("Modulator", is_up)
    freq = if_frequency(profile.tx_frequency_khz, transmit.lo_khz)
    level = profile.tx_level_dbm
    body = (
        f"<PRE>Modulator interface is {'UP' if is_up else 'DOWN'}\n"
        "Last U->D: never             U->D transitions: 0\n"
        "Last D->U: never             Counters cleared: never          \n"
        "----------------------------- Modulator settings -----------------------------\n"
        f"Freq: {freq:<7} FreqAdj: 0     SR: {profile.tx_symbol_rate:<6} SetLvl: {level:.1f} "
        f"Max: -1.0       10M: {_on_off(transmit.ref_10mhz)}\n"
        f"LO: {transmit.lo_khz:<9} FixCorr: 0     BR: {_bit_rate(profile):<6} OutLvl: "
        f"{level:.1f} TX: {_on_off(profile.tx_on and is_up)}         "
        f"24V: {_on_off(transmit.power)}\n"
        "------------------------------------------------------------------------------\n"
        f"Mode: DVB-S2  MODCOD: {MODCODS.get(profile.modcod, '?')}  "
        f"Rolloff: {5 if profile.rolloff_5 else 20}%  Pilots: {_on_off(profile.pilots).strip()}\n"
        "------------------------------------------------------------------------------\n"
        f"Rate/bps: {150 if is_up else 0}             Shaper_drops: 0\n"
    )
    return _document(body, refresh="/ss32?dJ=1")


def log_page(modem: EmulatedModem) -> str:
    lines = "".join(f"{event.uptime:<22}{event.message}\n" for event in modem.log)
    body = (
        "<FORM method-get action=ss52>Page-1 <INPUT type=submit name=ta  value=Next&nbsp;page>"
        " <INPUT type=submit name=ta  value=Previous&nbsp;page> <INPUT type=submit name=ta  "
        "value=Clear&nbsp;log><INPUT name=db type=hidden value=0></FORM>"
        f"<PRE>\n{lines}"
    )
    return _document(body, refresh="/ss52?dJ=1")


# --- настройки ------------------------------------------------------------------------------


def _rf_row(label: str, rf: RfInterface, names: dict[str, str], power_cell: str) -> str:
    ref = _checkbox(names["ref"], rf.ref_10mhz) if "ref" in names else ""
    return (
        f"<TR><TH>{label}<TD>{_text(names['lo'], rf.lo_khz)}<br>"
        "<span style='font-size:10px'>2675000-33000000</span>"
        f"{power_cell}<TD>{ref}<TD>{_checkbox(names['inv'], rf.spectral_inversion)}"
        f"<TD>{_text(names['adj'], rf.adjust_khz, 5)}"
    )


def site_setup_page(modem: EmulatedModem) -> str:
    site = modem.config.site
    lat, lon = site.latitude, site.longitude
    rx1 = _rf_row(
        "Rx1",
        site.rx1,
        {"lo": "df", "ref": "do", "inv": "dp", "adj": "dr"},
        f"<TD rowspan=2>{_checkbox('dn', site.rx1.power)}",
    )
    rx2 = _rf_row("Rx2", site.rx2, {"lo": "de", "inv": "dm", "adj": "dq"}, "")
    transmit = _rf_row(
        "Transmit",
        site.transmit,
        {"lo": "dd", "ref": "dh", "inv": "di", "adj": "dk"},
        f"<TD>{_checkbox('dg', site.transmit.power)}",
    )
    body = (
        "<CENTER><H3>Site setup</H3><BR><BR><FORM method-get action=cw2> <TABLE>"
        f"<TR><TD>Site name<TD>{_text('td', site.name, 20)}<TR><TH colspan=2>Location"
        f"<TR><TD>Latitude<TD>{_text('du', lat[0], 3)}  deg {_text('dv', lat[1], 2)} min "
        f"{_select('dw', {0: 'N', 1: 'S'}, lat[2])}"
        f"<TR><TD>Longitude<TD>{_text('dx', lon[0], 3)}  deg {_text('dy', lon[1], 2)} min "
        f"{_select('dz', {0: 'E', 1: 'W'}, lon[2])}</TABLE><BR><TABLE><TR><TD>RF interface"
        "<TH>LO (kHz)<TH>Power<TH>10MHz<TH>SpInv<TH>Frequency adjust (+/-kHz)<br>(0-4095)"
        f"{rx1}{rx2}{transmit}</TABLE><BR><TABLE><TR><TH colspan=2>Carrier search bw "
        "(+/- kHz)<TH colspan=2>Identification (hubs only)<TH>Global TX level"
        f"<TR><TD>SCPC mode (0-10000)<TD>{_text('dt', site.search_bw_khz, 4)}"
        f"<TD>Net ID (0-255)<TD>{_text('dc', site.net_id, 3)}<TD>Far end C/N (1-30) dB"
        f"<TR><TD>TDMA mode<TD>{_select('ds', TDMA_SEARCH, site.tdma_search)}"
        f"<TD>RF ID (0-255)<TD>{_text('db', site.rf_id, 3)}<TD>{_text('dl', site.far_end_cn, 3)}"
        "   <INPUT type=submit name=tb  value=Set></TABLE><BR>"
        "<INPUT type=submit name=tf  value=Apply></FORM>"
    )
    return _document(body)


PROFILE_AUTORUN_FIELDS = ("db", "dc", "dd", "de", "df", "dg", "dh", "di")


def profiles_page(modem: EmulatedModem) -> str:
    running = modem.running_profile()
    rows = "".join(
        f"<TR><TD>{p.number}<TD><A href=cb3?da={p.number}>{MODES[p.mode]}</A>"
        f"<TD>{'+' if p.valid else '&nbsp;'}<TD>{_checkbox(PROFILE_AUTORUN_FIELDS[i], p.autorun)}"
        f"<TD>{escape(p.title) or '&nbsp;'}           "
        f"<TD>{'<A href=cc3>*</A>' if running is p else '&nbsp;'}"
        f"<TD>{'1' if running is p else '&nbsp;'}"
        for i, p in enumerate(modem.config.profiles)
    )
    body = (
        "<CENTER><H3>Profiles</H3><FORM method-get action=cA3>  <TABLE border=2><TR><TH>Num"
        "<TH>Mode<TH>Valid<TH>Autorun<TH width=200>Title<TH>Run<TH>Runs"
        f"{rows}</TABLE><BR><INPUT type=submit name=ta  value=Apply></FORM>"
    )
    return _document(body)


def _profile_tabs(profile: Profile) -> str:
    n = profile.number
    return (
        f"<CENTER><H3>Profile {n} ({MODES[profile.mode]})</H3><A href=cb3?da={n}>Basic</A> | "
        f"<A href=cr3?da={n}>TDM/SCPC RX</A> | <A href=ct3?da={n}>TDM/SCPC TX</A> | "
        f"<A href=cm3?da={n}>Modulator</A> | <A href=cl3?da={n}>TLC</A> | "
        f"<A href=ca3?da={n}>TDM ACM</A> "
    )


def profile_basic_page(profile: Profile) -> str:
    others = {n: str(n) for n in range(2, 9)}
    body = (
        f"{_profile_tabs(profile)}<H3>Basic settings</H3><FORM method-get action=cB3>"
        f"<INPUT name=da type=hidden value={profile.number}><TABLE>"
        f"<TR><TD>Valid<TD>{_checkbox('db', profile.valid)}"
        f"<TR><TD>Autorun<TD>{_checkbox('dc', profile.autorun)}"
        f"<TR><TD>Mode<TD>{_select('dd', MODES, profile.mode)}"
        f"<TR><TD>Timeout (s) 10-250<TD>{_text('de', profile.timeout_s, 3)}"
        f"<TR><TD>Title<TD>{_text('ta', profile.title, 12)}</TABLE><BR>"
        "<INPUT type=submit name=tf  value=Apply><BR><BR>To profile "
        f"<SELECT name=df  >{''.join(f'<OPTION value={k}>{v}</OPTION>' for k, v in others.items())}"
        "</SELECT> <INPUT type=submit name=tb  value=Copy></FORM>"
        "<DIV align=left><A href=cc3>Back</A></DIV>"
    )
    return _document(body)


def profile_rx_page(profile: Profile) -> str:
    inputs = {0: "RX-1", 1: "RX-2"}
    body = (
        f"{_profile_tabs(profile)}<H3>TDM RX</H3><FORM method-get action=cR3>  <TABLE>"
        f"<TR><TD>Check RX<TD>{_checkbox('de', profile.check_rx)}"
        "<TR><TH colspan=2>Demodulator 1<TR>"
        f"<TR><TD>Enable<TD>{_checkbox('df', profile.dem1_enabled)}"
        f"<TR><TD>Input select<TD>{_select('dj', inputs, profile.dem1_input)}"
        f"<TR><TD><INPUT name=da type=hidden value={profile.number}>Frequency (kHz) "
        f"950000-32000000<TD>{_text('db', profile.rx_frequency_khz)}"
        f"<TR><TD>SymRate (kSps) 300-200000<TD>{_text('dc', profile.rx_symbol_rate, 5)}"
        f"<TR><TD>Slice / ISI (0-250)<TD>{_text('dm', profile.rx_slice, 3)}"
        "<TR><TH colspan=2>Demodulator 2"
        f"<TR><TD>Enable<TD>{_checkbox('dg', profile.dem2_enabled)}"
        f"<TR><TD>Input select<TD>{_select('dk', inputs, profile.dem2_input)}"
        f"<TR><TD>Frequency (kHz) 950000-32000000<TD>{_text('dh', profile.dem2_frequency_khz)}"
        f"<TR><TD>SymRate (kSps) 300-200000<TD>{_text('di', profile.dem2_symbol_rate, 5)}"
        "<TR><TH colspan=2>LNB voltage<TR><TD colspan=2>"
        f"<INPUT name=dl type=radio value=1 {' checked' if profile.lnb_13v else ''}>13V "
        f"<INPUT name=dl type=radio value=0 {'' if profile.lnb_13v else ' checked'}>18V"
        "</TABLE><BR><INPUT type=submit name=tf  value=Apply></FORM>"
        "<DIV align=left><A href=cc3>Back</A></DIV>"
    )
    return _document(body)


def profile_tx_page(profile: Profile) -> str:
    body = (
        f"{_profile_tabs(profile)}<H3>TDM TX</H3><FORM method-get action=cT3>"
        f"<INPUT name=da type=hidden value={profile.number}><TABLE>"
        f"<TR><TD>Frequency (kHz) 950000-32000000<TD>{_text('db', profile.tx_frequency_khz)}"
        f"<TR><TD>SymRate (kSps) 300-200000<TD>{_text('dc', profile.tx_symbol_rate, 5)}"
        f"<TR><TD>MODCOD<TD>{_select('de', MODCODS, profile.modcod)}"
        f"<TR><TD>Pilots<TD>{_checkbox('dg', profile.pilots)}"
        f"<TR><TD>Rolloff<TD>{_select('df', {0: '20%', 1: '5%'}, int(profile.rolloff_5))}"
        "</TABLE><BR><INPUT type=submit name=tf  value=Apply></FORM>"
        "<DIV align=left><A href=cc3>Back</A></DIV>"
    )
    return _document(body)


def profile_modulator_page(profile: Profile) -> str:
    body = (
        f"{_profile_tabs(profile)}<H3>Modulator</H3><FORM method-get action=cM3>  "
        f"<INPUT name=da type=hidden value={profile.number}><TABLE>"
        '<TR><TD><FONT style="BACKGROUND-COLOR: red">TX on</FONT>'
        f"<TD>{_checkbox('dd', profile.tx_on)}"
        f"<TR><TD>TX level (-dBm) 1.0-46.0<TD>{_text('db', profile.tx_level_int, 2)}"
        "<INPUT type=submit name=ta value=&#9652><INPUT type=submit name=ta value=&#9662>"
        f"&#149{_text('dc', profile.tx_level_dec, 1)}"
        "</TABLE><BR><INPUT type=submit name=tf  value=Apply></FORM>"
        "<DIV align=left><A href=cc3>Back</A></DIV>"
    )
    return _document(body)


def profile_tlc_page(profile: Profile) -> str:
    body = (
        f"{_profile_tabs(profile)}<H3>TX level control</H3><FORM method-get action=cL3>  "
        f"<INPUT name=da type=hidden value={profile.number}><TABLE>"
        f"<TR><TD>TLC enable<TD>{_checkbox('dh', profile.tlc_enabled)}"
        f"<TR><TD>Max TLC TX level (-dBm) 1-46<TD>{_text('di', profile.tlc_max_level, 3)}  "
        f"<TR><TD>Desired C/N on local hub/SCPC side (0.0-23.9)<TD>"
        f"{_text('dd', profile.tlc_cn_int, 2)} .{_text('de', profile.tlc_cn_dec, 1)}dB"
        "<TR><TD>Alternative IP TLC mode config<TD><A href=cc14>here</A></TABLE><BR>"
        "<INPUT type=submit name=tf  value=Apply></FORM>"
        "<DIV align=left><A href=cc3>Back</A></DIV>"
    )
    return _document(body)


# Max MODCOD на вкладке TDM ACM: в списке модема нет самых низких MODCOD (до QPSK 2/3).
ACM_MAX_MODCODS = {value: label for value, label in MODCODS.items() if value >= 6}


def profile_acm_page(profile: Profile) -> str:
    body = (
        f"{_profile_tabs(profile)}<H3>TDM ACM settings</H3><FORM method-get action=cA3>  "
        f"<INPUT name=da type=hidden value={profile.number}><TABLE>"
        f"<TR><TD>ACM enable<TD>{_checkbox('db', profile.acm_enabled)}"
        f"<TR><TD>Max MODCOD<TD>{_select('dg', ACM_MAX_MODCODS, profile.acm_max_modcod)}"
        f"<TR><TD>C/N threshold (dB) 0.0-5.9<TD>{_text('dj', profile.acm_threshold_int, 1)}."
        f"{_text('dk', profile.acm_threshold_dec, 1)}</TABLE><BR>"
        "<INPUT type=submit name=tf  value=Apply></FORM>"
        "<DIV align=left><A href=cc3>Back</A></DIV>"
    )
    return _document(body)


def routes_page(modem: EmulatedModem) -> str:
    rows = []
    for index, route in enumerate(modem.config.routes):
        link = f"<A href=ce4?da={index}>{escape(route.network)}</A>"
        if route.kind == "A":
            rows.append(
                f"<TR><TD>A<TD>-<TD>{link}<TD>{route.destination}<TD colspan=3>&nbsp;"
                f"<TD>{escape(route.title) or '&nbsp;'}"
            )
        elif route.kind == "M":
            rows.append(
                f"<TR><TD>M<TD>-<TD>{link}<TD>{route.destination}<TD>{route.svlan}"
                f"<TD>{route.priority}<TD>-<TD>{escape(route.title) or '&nbsp;'}"
            )
        else:
            rows.append(
                f"<TR><TD>V<TD>-<TD>{link}<TD colspan=4>&nbsp;<TD>{escape(route.title) or '&nbsp;'}"
            )
    body = (
        "<CENTER><H3>Routing table</H3><TABLE border=2 width=700>\t<TR><TH>T<TH>Vlan"
        "<TH>Net/Source<TH>Destination<TH>SVLAN<TH>Prio/Pol<TH>Shaper<TH>Title"
        f"{''.join(rows)}<TR><TD colspan=8 align=left><A href=cc4>To start</A></TABLE> "
        "<A href=cm4?da=0>Add TX map</A> | <A href=cx4?da=0>Add SVLAN RX</A>"
    )
    return _document(body)


PRIORITIES = {1: "P1L", 2: "P2", 3: "P3", 4: "P4M", 5: "P5", 6: "P6", 7: "P7H"}


def add_tx_map_page() -> str:
    body = (
        "<CENTER><H3>Add TX map</H3><span class=emu>форма эмулятора</span>"
        "<FORM method-get action=cM4><TABLE>"
        f"<TR><TD>IP network<TD>{_text('ia', '0.0.0.0', 15)}"
        f"<TR><TD>Mask (bits)<TD>{_text('ib', 24, 2)}"
        f"<TR><TD>SVLAN (1-4095)<TD>{_text('dc', 1, 4)}"
        f"<TR><TD>Station (1-16000)<TD>{_text('dd', 0, 5)}"
        f"<TR><TD>Priority<TD>{_select('de', PRIORITIES, 4)}"
        f"<TR><TD>Title<TD>{_text('ta', '', 12)}</TABLE><BR>"
        "<INPUT type=submit name=tf  value=Apply></FORM><A href=cc4>Back</A>"
    )
    return _document(body)


def add_svlan_rx_page() -> str:
    body = (
        "<CENTER><H3>Add SVLAN RX</H3><span class=emu>форма эмулятора</span>"
        f"<FORM method-get action=cX4><TABLE><TR><TD>SVLAN (1-4095)<TD>{_text('dc', 1, 4)}"
        f"<TR><TD>Title<TD>{_text('ta', '', 12)}</TABLE><BR>"
        "<INPUT type=submit name=tf  value=Apply></FORM><A href=cc4>Back</A>"
    )
    return _document(body)


def route_page(modem: EmulatedModem, index: int) -> str:
    route = modem.config.routes[index]
    body = (
        f"<CENTER><H3>{escape(route.network)}</H3><span class=emu>форма эмулятора</span>"
        f"<FORM method-get action=cD4><INPUT name=da type=hidden value={index}>"
        "<INPUT type=submit name=tf  value=Delete></FORM><A href=cc4>Back</A>"
    )
    return _document(body)


def config_banks_page(modem: EmulatedModem) -> str:
    body = (
        "<CENTER><TABLE border=2><TR><TH>Bank<TH>SW version<TH>Sequence<TH>Save Time"
        f"<TR><TD>0    <TD>03050043<TD>{modem.save_sequence}<TD>{modem.save_uptime}      "
        "<TR><TD>1    <TD colspan=4>Empty</TABLE><BR><BR><TABLE><FORM method-get action=cw1>"
        "<TR><TH colspan=3>Flash<TR><TD>Bank <SELECT name=da  ><OPTION value=0  selected>"
        "0(Main)</OPTION><OPTION value=1 >1</OPTION><OPTION value=2 >Factory default</OPTION>"
        "</SELECT>\t<TD><INPUT type=submit name=tc  value=Save><TD><INPUT type=submit "
        "name=tc  value=Load></FORM></TABLE>"
    )
    return _document(body)


def css(name: str) -> str:
    return {"ls.css": STYLE_PAGE, "ly.css": STYLE_HEADER, "li.css": STYLE_MENU}.get(name, "")
