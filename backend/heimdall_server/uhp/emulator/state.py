"""Состояние эмулируемых модемов и упрощённая модель «эфира» между ними.

Модель не претендует на радиофизику: она нужна, чтобы студент или разработчик, меняя те же
поля, что и на реальном UHP-20X, видел реакцию модема (захват несущей, C/N), а Heimdall
мог проверить свои правила без железа.

Три среды:
- `cable` — модемы соединены по ПЧ попарно (0↔1, 2↔3, …): выход TX одного идёт на RX-1
  другого, частоты не сдвигаются;
- `bus` — общая шина ПЧ (сумматор/делитель): каждый слышит всех (и себя), частоты не
  сдвигаются;
- `satellite` — общий транспондер: каждый слышит всех (и себя), принятая частота = частота
  передачи − `translation_khz` (для C-диапазона обычно 2 325 000 кГц).

На общей среде несущие, которые перекрываются по спектру на частоте приёма, мешают друг другу:
демодулятор их не захватывает.
"""

import copy
import time
from dataclasses import dataclass, field
from typing import Literal

Medium = Literal["cable", "bus", "satellite"]

MODES: dict[int, str] = {
    0: "none",
    1: "SCPC modem",
    2: "Star station",
    3: "Mesh station",
    4: "Hubless station",
    5: "DAMA station",
    6: "CrossPol test",
    9: "Star hub",
    10: "MF hub",
    11: "Outroute",
    12: "Inroute",
    13: "MF inroute",
    14: "Hubless master",
    15: "DAMA hub",
    16: "DAMA inroute",
    17: "Channel simulator",
    18: "Spectrum Analyzer",
    19: "Commissioning unit",
}
SCPC_MODE = 1

MODCODS: dict[int, str] = {
    1: "SF QPSK 1/4",
    2: "SF QPSK 1/3",
    3: "SF QPSK 2/5",
    4: "SF QPSK 1/2",
    5: "SF QPSK 3/5",
    6: "SF QPSK 2/3",
    7: "SF QPSK 3/4",
    8: "SF QPSK 4/5",
    9: "SF QPSK 5/6",
    10: "SF QPSK 8/9",
    12: "SF 8PSK 3/5",
    13: "SF 8PSK 2/3",
    14: "SF 8PSK 3/4",
    15: "SF 8PSK 5/6",
    16: "SF 8PSK 8/9",
    18: "SF 16APSK 2/3",
    19: "SF 16APSK 3/4",
    20: "SF 16APSK 4/5",
    21: "SF 16APSK 5/6",
    22: "SF 16APSK 8/9",
    24: "SF 32APSK 3/4",
    25: "SF 32APSK 4/5",
    26: "SF 32APSK 5/6",
    27: "SF 32APSK 8/9",
}

# Диапазон ПЧ L-диапазона, в котором работают модулятор и демодулятор модема.
IF_MIN_KHZ = 950_000
IF_MAX_KHZ = 2_150_000

# Пересчёт частоты транспондером C-диапазона (6 → 4 ГГц) и гетеродины из захвата трафика.
C_BAND_TRANSLATION_KHZ = 2_325_000
SATELLITE_BUC_LO_KHZ = 4_750_000
SATELLITE_LNB_LO_KHZ = 5_150_000


@dataclass
class RfInterface:
    lo_khz: int = 0
    power: bool = False
    ref_10mhz: bool = False
    spectral_inversion: bool = False
    adjust_khz: int = 0


@dataclass
class SiteSetup:
    name: str = "UHP"
    latitude: tuple[str, str, int] = ("0", "0", 0)  # градусы, минуты, 0=N / 1=S
    longitude: tuple[str, str, int] = ("0", "0", 0)  # градусы, минуты, 0=E / 1=W
    rx1: RfInterface = field(default_factory=RfInterface)
    rx2: RfInterface = field(default_factory=RfInterface)
    transmit: RfInterface = field(default_factory=RfInterface)
    search_bw_khz: int = 800
    net_id: int = 0
    rf_id: int = 0
    tdma_search: int = 1
    far_end_cn: int = 0


@dataclass
class Profile:
    number: int
    mode: int = 0
    valid: bool = False
    autorun: bool = False
    timeout_s: int = 40
    title: str = ""
    check_rx: bool = False
    dem1_enabled: bool = True
    dem1_input: int = 0  # 0 = RX-1, 1 = RX-2
    rx_frequency_khz: int = 950_000
    rx_symbol_rate: int = 1000
    rx_slice: int = 0
    dem2_enabled: bool = False
    dem2_input: int = 0
    dem2_frequency_khz: int = 952_000
    dem2_symbol_rate: int = 1000
    lnb_13v: bool = False  # иначе 18 В
    tx_frequency_khz: int = 950_000
    tx_symbol_rate: int = 1000
    modcod: int = 4
    pilots: bool = False
    rolloff_5: bool = False  # иначе 20 %
    tx_on: bool = False
    tx_level_int: int = 20  # «−dBm», целая часть
    tx_level_dec: int = 0  # десятые доли
    # Вкладка TLC: автоматическое управление уровнем передачи.
    tlc_enabled: bool = False
    tlc_max_level: int = 1  # «−dBm»
    tlc_cn_int: int = 8  # желаемое C/N у корреспондента, целые и десятые доли дБ
    tlc_cn_dec: int = 0
    # Вкладка TDM ACM: адаптивный выбор MODCOD.
    acm_enabled: bool = False
    acm_max_modcod: int = 0  # 0 — не выбран, как у модема с заводскими настройками
    acm_threshold_int: int = 1  # порог C/N, целые и десятые доли дБ
    acm_threshold_dec: int = 0

    @property
    def tx_level_dbm(self) -> float:
        return -(self.tx_level_int + self.tx_level_dec / 10)


@dataclass
class Route:
    kind: Literal["A", "M", "V"]
    network: str  # «10.0.1.101 /24» или «Svlan-200»
    destination: str = ""
    svlan: int | None = None
    priority: str = ""
    title: str = ""


@dataclass
class ModemConfig:
    site: SiteSetup = field(default_factory=SiteSetup)
    profiles: list[Profile] = field(
        default_factory=lambda: [Profile(number) for number in range(1, 9)]
    )
    routes: list[Route] = field(default_factory=list)

    def profile(self, number: int) -> Profile:
        return self.profiles[number - 1]


@dataclass
class Reception:
    locked: bool
    cn_db: float = 0.0
    level_dbm: float = -70.0
    modcod: str | None = None
    offset_khz: int = 0


def if_frequency(rf_khz: int, lo_khz: int) -> int:
    return abs(rf_khz - lo_khz) if lo_khz else rf_khz


def bandwidth_khz(symbol_rate: int, rolloff_5: bool = False) -> float:
    """Полоса несущей DVB-S2: SR × (1 + rolloff)."""
    return symbol_rate * (1.05 if rolloff_5 else 1.2)


def format_uptime(seconds: float) -> str:
    total = int(seconds)
    return f"+{total // 3600:02d}:{total // 60 % 60:02d}:{total % 60:02d}"


@dataclass
class LogEvent:
    uptime: str
    message: str


class EmulatedModem:
    def __init__(self, serial_number: str, management_ip: str) -> None:
        self.serial_number = serial_number
        self.management_ip = management_ip
        self.started_at = time.monotonic()
        self.config = factory_config(management_ip)
        self.saved = copy.deepcopy(self.config)
        self.save_sequence = 1
        self.save_uptime = format_uptime(0)
        self.log: list[LogEvent] = []
        self._last_states: dict[str, bool] = {}
        self.air: Air | None = None
        self.add_log("POWER_ON reboot (0000)")

    # --- время и журнал ---
    @property
    def uptime(self) -> str:
        return format_uptime(time.monotonic() - self.started_at)

    def add_log(self, message: str) -> None:
        self.log.insert(0, LogEvent(self.uptime, message))
        del self.log[200:]

    def track(self, name: str, is_up: bool, extra: str = "") -> None:
        """Пишет в журнал смену состояния интерфейса, как модем: «Demodulator-1 UP CN=18.0»."""
        previous = self._last_states.get(name)
        self._last_states[name] = is_up
        if previous is None and not is_up:
            return
        if previous != is_up:
            self.add_log(f"{name} {'UP' if is_up else 'DOWN'}{extra}")

    # --- конфигурация ---
    def save_config(self) -> None:
        self.saved = copy.deepcopy(self.config)
        self.save_sequence += 1
        self.save_uptime = self.uptime
        self.add_log("Config 0 saved")

    def load_saved(self) -> None:
        self.config = copy.deepcopy(self.saved)
        self.add_log("Config 0 loaded")

    def load_factory(self) -> None:
        self.config = factory_config(self.management_ip)
        self.add_log("Factory config loaded")

    # --- работа профиля ---
    def running_profile(self) -> Profile | None:
        return next(
            (p for p in self.config.profiles if p.valid and p.autorun and p.mode != 0), None
        )

    def scpc_profile(self) -> Profile | None:
        profile = self.running_profile()
        return profile if profile is not None and profile.mode == SCPC_MODE else None

    def modulator_up(self) -> bool:
        profile = self.scpc_profile()
        if profile is None or not profile.tx_on:
            return False
        lo = self.config.site.transmit.lo_khz
        return IF_MIN_KHZ <= if_frequency(profile.tx_frequency_khz, lo) <= IF_MAX_KHZ

    def radiated_carrier(self) -> tuple[int, Profile] | None:
        """Частота несущей на выходе тракта передачи, если она реально излучается."""
        profile = self.scpc_profile()
        if profile is None or not self.modulator_up():
            return None
        transmit = self.config.site.transmit
        if transmit.lo_khz and not transmit.power:
            return None  # BUC без питания 24 В ничего не излучает
        if transmit.lo_khz and (transmit.lo_khz > profile.tx_frequency_khz) != (
            transmit.spectral_inversion
        ):
            return None  # спектр инвертирован: демодулятор корреспондента не захватит
        return profile.tx_frequency_khz, profile

    def reception(self) -> Reception:
        profile = self.scpc_profile()
        if profile is None or not profile.dem1_enabled or profile.dem1_input != 0:
            return Reception(locked=False)
        rx1 = self.config.site.rx1
        if rx1.lo_khz and not rx1.power:
            return Reception(locked=False, level_dbm=-75.0)  # LNB без питания
        if rx1.lo_khz and (rx1.lo_khz > profile.rx_frequency_khz) != rx1.spectral_inversion:
            return Reception(locked=False, level_dbm=-55.0)
        if not IF_MIN_KHZ <= if_frequency(profile.rx_frequency_khz, rx1.lo_khz) <= IF_MAX_KHZ:
            return Reception(locked=False)
        if self.air is None:
            return Reception(locked=False)
        carriers = self.air.carriers_for(self)
        channel = bandwidth_khz(profile.rx_symbol_rate)
        overlapping = [
            sender
            for frequency, sender in carriers
            if 2 * abs(frequency - profile.rx_frequency_khz)
            < channel + bandwidth_khz(sender.tx_symbol_rate, sender.rolloff_5)
        ]
        if len(overlapping) > 1:
            # Две несущие на одной частоте: помеха, демодулятор не захватывает ни одну.
            level = max(sender.tx_level_dbm for sender in overlapping) - 36.0
            return Reception(locked=False, level_dbm=round(level, 1))
        best: Reception | None = None
        for frequency, sender in carriers:
            offset = frequency - profile.rx_frequency_khz
            if abs(offset) > self.config.site.search_bw_khz:
                continue
            if sender.tx_symbol_rate != profile.rx_symbol_rate:
                continue
            level = sender.tx_level_dbm - 36.0
            cn = max(0.0, min(25.0, 36.0 + sender.tx_level_dbm))
            candidate = Reception(
                locked=cn > 1.0,
                cn_db=round(cn, 1),
                level_dbm=round(level, 1),
                modcod=MODCODS.get(sender.modcod),
                offset_khz=offset,
            )
            if best is None or abs(candidate.offset_khz) < abs(best.offset_khz):
                best = candidate
        return best or Reception(locked=False, level_dbm=-54.0)


def factory_config(management_ip: str) -> ModemConfig:
    config = ModemConfig()
    config.routes = [
        Route("A", "192.168.222.222 /29", "LAN, LOCAL", title="loc acc 1"),
        Route("A", f"{management_ip} /24", "LAN, LOCAL", title="loc acc 3"),
    ]
    return config


class Air:
    def __init__(self, medium: Medium = "cable", translation_khz: int = 0) -> None:
        self.medium = medium
        self.translation_khz = translation_khz if medium == "satellite" else 0
        self.modems: list[EmulatedModem] = []

    def add(self, modem: EmulatedModem) -> EmulatedModem:
        modem.air = self
        self.modems.append(modem)
        return modem

    def peer_of(self, modem: EmulatedModem) -> EmulatedModem | None:
        index = self.modems.index(modem)
        peer = index ^ 1  # 0↔1, 2↔3, …
        return self.modems[peer] if peer < len(self.modems) else None

    def carriers_for(self, receiver: EmulatedModem) -> list[tuple[int, Profile]]:
        if self.medium == "cable":
            peer = self.peer_of(receiver)
            senders = [peer] if peer is not None else []
        else:
            senders = self.modems
        carriers = []
        for sender in senders:
            carrier = sender.radiated_carrier()
            if carrier is not None:
                frequency, profile = carrier
                carriers.append((frequency - self.translation_khz, profile))
        return carriers


def configure_ready_pair(
    first: EmulatedModem, second: EmulatedModem, air: Air, offset_khz: int = 0
) -> None:
    """Пара, настроенная по пособию (рис. 2.6–2.10): связь поднимается сразу.

    Для отладки дашборда и демонстрации; студенты начинают с заводских настроек. На общей
    среде у каждой пары свои частоты: `offset_khz` сдвигает частотный план пары.
    """
    # TX: частота, SR, MODCOD
    plan = ((1_410_000 + offset_khz, 1500, 4), (1_400_000 + offset_khz, 1000, 9))
    for modem, (tx, rx) in ((first, (plan[0], plan[1])), (second, (plan[1], plan[0]))):
        site = modem.config.site
        profile = modem.config.profile(1)
        profile.mode, profile.valid, profile.autorun, profile.title = SCPC_MODE, True, True, ""
        profile.tx_frequency_khz, profile.tx_symbol_rate, profile.modcod = tx
        profile.rx_frequency_khz, profile.rx_symbol_rate = rx[0], rx[1]
        profile.tx_on, profile.tx_level_int = True, 18
        if air.medium == "satellite":
            # Гетеродины BUC и LNB C-диапазона — как у модема из захвата трафика.
            profile.tx_frequency_khz = SATELLITE_BUC_LO_KHZ + tx[0]
            profile.rx_frequency_khz = SATELLITE_BUC_LO_KHZ + rx[0] - air.translation_khz
            site.transmit = RfInterface(lo_khz=SATELLITE_BUC_LO_KHZ, power=True)
            site.rx1 = RfInterface(
                lo_khz=SATELLITE_LNB_LO_KHZ,
                power=True,
                spectral_inversion=SATELLITE_LNB_LO_KHZ > profile.rx_frequency_khz,
            )
        modem.save_config()
