"""Варианты веб-интерфейса модемов UHP: чем страницы разных прошивок отличаются друг от друга.

Разбор в `parser.py` сам устойчив к мелочам: колонки псевдотаблиц и таблиц ищет по заголовкам,
поля, которых у прошивки нет, оставляет None. Здесь собрано только то, что нужно знать заранее:
- как узнать прошивку по странице Overview (`/ss40`: строки SW и Ver);
- где одно и то же поле у разных прошивок означает разное или задаётся по-разному;
- как подписаны поля в веб-интерфейсе — подсказки студенту называют их так, как он их видит.

Новая прошивка (например, модемы РМ № 2 и № 3): снять её страницы в `tests/fixtures/<папка>/`,
добавить сюда запись `UhpVariant` в `VARIANTS` (выше общего UHP_20X) и проверить разбор тестом.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final, Literal

# Как на вкладке TDM/SCPC TX задаётся MODCOD:
# - "modcod" — одним списком `de` с подписями «SF QPSK 5/6», Pilots — флажок `dg`, Rolloff — `df`;
# - "s2_mode_fec" — тип кадра списком `dd` S2-mode (CCM / ACM-LF / ACM-SF) и отдельно
#   FEC/MODCOD списком `de` («S2-QP-5/6», «DVB 3/4»); Pilots и Rolloff не настраиваются.
TxModcodStyle = Literal["modcod", "s2_mode_fec"]


@dataclass(frozen=True)
class UhpVariant:
    key: str
    title: str
    # По Overview: регулярные выражения (re.search) для строки после «SW:» и для версии «Ver:».
    sw_pattern: str
    version_pattern: str
    # Строки таблицы интерфейсов Overview, названные иначе, → имена из parser.INTERFACE_NAMES.
    interface_aliases: Mapping[str, str] = field(default_factory=dict)
    # Site setup (`/cc2`): есть ли строка Rx2 (поля de, dm, dq). Без неё один вход «Receive»,
    # а `dq` у такой прошивки — подстройка частоты приёма TDMA, не Rx2.
    site_has_rx2: bool = True
    # TDM/SCPC RX (`/cr3`): есть ли выбор входа RX-1/RX-2 (`dj`) и напряжения LNB (`dl`).
    rx_input_select: bool = True
    rx_lnb_voltage_select: bool = True
    tx_modcod: TxModcodStyle = "modcod"
    # Вкладка Modulator: TX level (−dBm) вводится от 1.0 до этого числа (самый слабый сигнал).
    tx_level_max_db: float = 46.0
    # Подписи в веб-интерфейсе для подсказок.
    site_rx_row: str = "Rx1"
    rx_enable_label: str = "Demodulator 1 (Enable)"
    acm_tab: str = "TDM ACM"

    def matches(self, sw: str, version: str) -> bool:
        return bool(re.search(self.sw_pattern, sw) and re.search(self.version_pattern, version))


# UHP-20X 3.5.0.43 (модемы аудитории до ноября 2026, Р-448ТН на них снят в r448tn_c_station*)
# и CEL-20X 3.8.1.40 (cel20x*): у них один веб-интерфейс, отличия 3.8 (колонка RIP в маршрутах,
# скрытый флажок Demodulator 1, «LNB-pwr: 18V») parser разбирает сам.
UHP_20X: Final = UhpVariant(
    key="uhp20x",
    title="UHP-20X / CEL-20X, ПО 3.5–3.8",
    sw_pattern=r"^(?:UHP|CEL)-",
    version_pattern=r"",
)

# «UHP ACM S2 SCPC/Hub SW3», ПО 3.0.28-D2 от 14.08.2014 (tests/fixtures/uhp_sw3_0_28_*): модемы
# РМ № 1 с ноября 2026. Один демодулятор и один вход приёма, MODCOD — S2-mode + FEC/MODCOD.
UHP_SW3_0: Final = UhpVariant(
    key="uhp-sw3.0",
    title="UHP ACM S2 SCPC/Hub SW3, ПО 3.0",
    sw_pattern=r"\bSW3\b",
    version_pattern=r"^3\.0\.",
    interface_aliases={"Demodulator": "Demodulator-1"},
    site_has_rx2=False,
    rx_input_select=False,
    rx_lnb_voltage_select=False,
    tx_modcod="s2_mode_fec",
    tx_level_max_db=36.0,
    site_rx_row="Receive",
    rx_enable_label="Demodulator enable",
    acm_tab="ACM",
)

# Порядок важен: первая подходящая запись. Общий UHP_20X — последним.
VARIANTS: Final[tuple[UhpVariant, ...]] = (UHP_SW3_0, UHP_20X)
# Прошивка, которую не узнали: разбираем как самую распространённую (так было до вариантов).
DEFAULT_VARIANT: Final = UHP_20X


def detect_variant(sw: str, version: str) -> UhpVariant:
    return next((v for v in VARIANTS if v.matches(sw, version)), DEFAULT_VARIANT)


def variant_by_key(key: str | None) -> UhpVariant:
    """Вариант по ключу из снимка; старые снимки без ключа — UHP-20X."""
    return next((v for v in VARIANTS if v.key == key), DEFAULT_VARIANT)


# --- MODCOD прошивки 3.0 → «SF QPSK 5/6», как у 3.5 -----------------------------------------

S2_MODULATIONS: Final = {"QP": "QPSK", "8P": "8PSK", "16AP": "16APSK", "32AP": "32APSK"}
# Тип кадра по S2-mode. ACM-SF — короткий кадр (16 200 бит), ACM-LF — длинный (64 800 бит).
# CCM на странице тип кадра не показывает; считаем его нормальным (длинным) кадром, как в
# DVB-S2 CCM по умолчанию, — допущение, на модеме не проверено (оба модема стоят в ACM-SF).
S2_FRAMES: Final = {"ACM-SF": "SF", "ACM-LF": "LF", "CCM": "LF"}


def normalize_s2_modcod(s2_mode: str | None, fec: str | None) -> str | None:
    """«ACM-SF» + «S2-QP-5/6» → «SF QPSK 5/6»; «DVB 3/4» (DVB-S) → «DVB-S QPSK 3/4».

    Незнакомая подпись остаётся как есть: проверка MODCOD её просто не примет.
    """
    if not fec:
        return None
    fec = " ".join(fec.split())
    if match := re.fullmatch(r"DVB\s+(\d+/\d+)", fec):
        return f"DVB-S QPSK {match.group(1)}"
    match = re.fullmatch(r"S2-(\w+?)-(\d+/\d+)", fec)
    if match is None or match.group(1) not in S2_MODULATIONS:
        return fec
    frame = S2_FRAMES.get(s2_mode or "")
    modcod = f"{S2_MODULATIONS[match.group(1)]} {match.group(2)}"
    return f"{frame} {modcod}" if frame else modcod


def modcod_setting(variant: UhpVariant, modcod: str) -> str:
    """Как выбрать нормализованный MODCOD («SF QPSK 5/6») в веб-интерфейсе этой прошивки."""
    if variant.tx_modcod == "modcod":
        return f"MODCOD {modcod}"
    match = re.fullmatch(r"(SF|LF) (\w+) (\d+/\d+)", modcod)
    short = {name: code for code, name in S2_MODULATIONS.items()}
    if match is None or match.group(2) not in short:
        return f"FEC/MODCOD {modcod}"
    s2_mode = "ACM-SF" if match.group(1) == "SF" else "ACM-LF"
    return f"S2-mode {s2_mode}, FEC/MODCOD S2-{short[match.group(2)]}-{match.group(3)}"
