"""Нормализованное состояние модема UHP: то, что Heimdall читает с его страниц.

Модели общие для всех вариантов веб-интерфейса (`variants.py`): чего у прошивки нет, то None.

Частоты — в кГц, как в веб-интерфейсе модема, уровни — в dBm, скорости — в кСимв/с.
«RF»-частоты профиля — это частоты на входе LNB и выходе BUC; «IF» (ПЧ L-диапазона) —
то, что видит сам модем: |RF − LO|, а при LO = 0 они совпадают.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from heimdall_server.uhp.variants import DEFAULT_VARIANT


class UhpInterface(BaseModel):
    name: str  # Ethernet, Demodulator-1, Demodulator-2, Modulator
    state: str  # Up, Down, Disabled
    info: str
    tx_rate_bps: int | None
    rx_rate_bps: int | None
    rx_errors: int | None


class UhpOverview(BaseModel):
    """Страница Overview (`/ss40`)."""

    serial_number: str
    model: str  # UHP-20X, CEL-20X, «UHP ACM S2 SCPC/Hub SW3»
    software_version: str  # 3.5.0.43, 3.0.28-D2
    # Вариант веб-интерфейса (variants.py) — по нему проверки называют поля так, как на модеме.
    # В снимках до вариантов поля нет: это были UHP-20X / CEL-20X.
    variant: str = DEFAULT_VARIANT.key
    cpu_load_percent: int | None
    temperature_c: int | None
    profile_state: str | None  # UP, если профиль запущен
    profile_uptime: str | None
    interfaces: list[UhpInterface]

    def interface(self, name: str) -> UhpInterface | None:
        return next((item for item in self.interfaces if item.name == name), None)


class UhpUnitState(BaseModel):
    """Network → Overview (`/ss37`)."""

    mode: str  # SCPC modem, Star station, …
    state: str  # Operation, …
    inroute: str | None
    # Номер станции в сети центра (блок Station, `Number:`); по нему станция ищется на странице
    # станций центра. None — не станция или центр её ещё не принял.
    station_number: int | None = None


class UhpDemodulatorStatus(BaseModel):
    """System → Demodulator (`/ss33`): что реально принимает демодулятор 1."""

    is_up: bool
    lnb_power: bool
    ref_10mhz: bool
    search_bw_khz: int | None
    # None — строки настроек на странице нет (интерфейс выключен, профиль не запущен).
    lo_khz: int | None = None
    if_frequency_khz: int | None = None
    symbol_rate_ksps: int | None = None
    input: str | None  # RX-1 / RX-2; None — у прошивки один вход (3.0)
    spectral_inversion: bool
    input_level_dbm: float | None
    modcod: str | None
    cn_db: float | None
    rx_offset_khz: int | None


class UhpModulatorStatus(BaseModel):
    """System → Modulator (`/ss32`)."""

    is_up: bool
    # None — строки настроек на странице нет (интерфейс выключен, профиль не запущен).
    if_frequency_khz: int | None = None
    lo_khz: int | None = None
    symbol_rate_ksps: int | None = None
    set_level_dbm: float | None
    output_level_dbm: float | None
    tx_on: bool
    # False в tx_on сам по себе не доказывает TX OFF: поле могло отсутствовать на странице.
    tx_reported: bool = False
    buc_power_24v: bool
    ref_10mhz: bool
    mode: str | None  # DVB-S2
    modcod: str | None
    rolloff_percent: int | None
    pilots: bool | None


class UhpRfInterface(BaseModel):
    """Строка таблицы RF interface в Site setup."""

    lo_khz: int
    # Питание LNB (13/18 В) общее для Rx1 и Rx2; для Transmit — питание BUC 24 В.
    power: bool
    ref_10mhz: bool
    spectral_inversion: bool
    frequency_adjust_khz: int


class UhpSiteSetup(BaseModel):
    """Site setup (`/cc2`)."""

    site_name: str
    latitude: str  # «55°45' N»: в «точке-точке» не используется, храним для справки
    longitude: str
    rx1: UhpRfInterface  # у прошивки 3.0 единственный вход приёма — строка «Receive»
    rx2: UhpRfInterface | None = None  # None — второго входа у прошивки нет (3.0)
    transmit: UhpRfInterface
    carrier_search_bw_khz: int


class UhpProfileSlot(BaseModel):
    """Строка таблицы Profiles (`/cc3`)."""

    number: int
    mode: str  # none, SCPC modem, …
    valid: bool
    autorun: bool
    running: bool
    runs: int | None
    title: str


class UhpProfileRx(BaseModel):
    demodulator1_enabled: bool
    input: str | None  # RX-1 / RX-2; None — выбора входа у прошивки нет (3.0)
    frequency_khz: int
    symbol_rate_ksps: int
    lnb_voltage: Literal[13, 18] | None


class UhpProfileTx(BaseModel):
    frequency_khz: int
    symbol_rate_ksps: int
    # Как у 3.5: «SF QPSK 5/6» (кадр, модуляция, кодовая скорость); 3.0 приводится к нему же.
    modcod: str | None
    pilots: bool | None  # None — у прошивки нет такой настройки (3.0)
    rolloff_percent: int | None


class UhpProfileModulator(BaseModel):
    tx_on: bool
    tx_level_dbm: float


class UhpReturnChannel(BaseModel):
    """Вкладка Return channel профиля DAMA hub: кому центр разрешает передавать и на какой частоте.

    Станция своей вкладки передачи не имеет — её частоту, скорость и уровень задаёт центр.
    """

    index: int  # 0 — Return channel 1, 1 — Return channel 2
    station_number: int
    serial_number: int  # последние 5 цифр SN станции
    frequency_khz: int
    symbol_rate_ksps: int
    rolloff_percent: int | None
    tx_level_dbm: float
    tx_mode_on: bool
    tx_mode: str | None = None  # OFF, ON, Pure carrier; None — поле не прочитано


class UhpTdmaChannel(BaseModel):
    """Строка таблицы каналов на вкладке TDMA RF."""

    number: int
    enabled: bool
    rx_khz: int
    tx_khz: int


class UhpTdmaRf(BaseModel):
    """Вкладка TDMA RF профиля MF hub (`/cd3?da=N`): обратные каналы станций."""

    symbol_rate_ksps: int
    modcod: str | None
    channels: list[UhpTdmaChannel]


class UhpTdmaProtocol(BaseModel):
    """Вкладка TDMA prot профиля MF hub (`/cp3?da=N`)."""

    inroute_number: int
    frame_length: int
    slot_size: int
    stations: int
    do_not_check_stations: bool


class UhpTdmaAcm(BaseModel):
    """Вкладка TDMA ACM профиля MF hub (`/cg3?da=N`)."""

    enabled: bool
    active_modcods: list[str]  # отмеченные в столбце Active, как подписаны на модеме


class UhpProfileConfig(BaseModel):
    """Вкладки профиля. Какие из них есть, зависит от режима: у SCPC modem — Basic, TDM/SCPC RX,
    TDM/SCPC TX, Modulator; у DAMA hub ещё Return channel 1 и 2; у DAMA station — только приём
    (передачу станции задаёт центр), поэтому tx и modulator у неё None; у MF hub ещё вкладки TDMA,
    у Star station нет TDM/SCPC TX."""

    number: int
    mode: str
    valid: bool
    autorun: bool
    timeout_s: int | None
    title: str
    rx: UhpProfileRx
    tx: UhpProfileTx | None = None
    modulator: UhpProfileModulator | None = None
    return_channels: list[UhpReturnChannel] = []
    # Вкладки TLC и TDM ACM: включены ли адаптивные режимы. None — вкладку не читали.
    tlc_enabled: bool | None = None
    acm_enabled: bool | None = None
    # Значения вкладки TLC. Max TLC TX level есть у всех, Desired C/N — только у центра.
    tlc_max_level_db: int | None = None
    tlc_desired_cn_hub_db: float | None = None
    tlc_desired_cn_stations_db: float | None = None
    # Вкладки TDMA центра (MF hub). None — вкладку не читали.
    tdma_rf: UhpTdmaRf | None = None
    tdma_protocol: UhpTdmaProtocol | None = None
    tdma_acm: UhpTdmaAcm | None = None


RouteKind = Literal["ip_address", "tx_map", "svlan_rx", "other"]


class UhpRoute(BaseModel):
    """Строка Routing table (`/cc4`)."""

    kind: RouteKind
    type_code: str  # A, M, V, …
    vlan: str | None
    network: str  # «10.0.1.191 /24», «Svlan-200»
    destination: str | None
    svlan: int | None
    priority: str | None
    title: str


class UhpConfigBank(BaseModel):
    """Save/load (`/cc1`): сохранённые конфигурации во flash."""

    bank: int
    software_version: str | None
    sequence: int | None  # растёт при каждом Save config
    save_time: str | None


class UhpLogEntry(BaseModel):
    uptime: str
    message: str


class UhpHubStation(BaseModel):
    """Строка страницы Network → Stations центра (`/ss24`)."""

    number: int  # столбец Stn, у станции то же число в `Number:` её страницы ss37
    state: str  # UP, OFF, …
    cn_db: float | None  # столбец BdRX: C/N обратного канала станции на центре

    @property
    def is_up(self) -> bool:
        return self.state == "UP"


class UhpStatus(BaseModel):
    """Быстро меняющееся состояние: опрашивается часто."""

    overview: UhpOverview
    unit: UhpUnitState
    demodulator: UhpDemodulatorStatus
    modulator: UhpModulatorStatus
    # Только у центра (MF hub): как он принимает станции. В старых снимках поля нет.
    hub_stations: list[UhpHubStation] = []


class UhpAllowedStation(BaseModel):
    """Разрешённая станция из Network → Stations (`/cc24`), не состояние связи `/ss24`."""

    number: int
    enabled: bool
    serial_number: int | None


class UhpStationTable(BaseModel):
    size: int
    stations: list[UhpAllowedStation]


class UhpConfig(BaseModel):
    """Настройки: меняются, только когда студент что-то применил."""

    site: UhpSiteSetup
    profiles: list[UhpProfileSlot]
    active_profile: UhpProfileConfig | None
    routes: list[UhpRoute]
    config_banks: list[UhpConfigBank]
    # Только MF hub. None — страницу не прочитали, а не пустой разрешённый список.
    station_table: UhpStationTable | None = None


class UhpSnapshot(BaseModel):
    observed_at: datetime
    status: UhpStatus
    config: UhpConfig | None
