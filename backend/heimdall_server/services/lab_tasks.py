"""Задание студенту в лабораторной с модемами: что и с какими значениями настроить на своём модеме.

Частоты выдаются по номеру пары, чтобы пары на общей шине ПЧ не мешали друг другу: пара N на
50 МГц выше пары N − 1 (план из docs/laboratories.md). Значения рассчитаны на связь по ПЧ
(LO = 0): частота в профиле — это частота в кабеле. Через спутник частоты зависят от LO и
транспондера, их называет преподаватель.

Шаги написаны для того, кто видит веб-интерфейс модема впервые: куда нажать, что вписать в
какое поле, какую кнопку нажать. Названия — как на CEL-20X с прошивкой 3.8.1.40 (страницы
модема .104 в tests/fixtures/cel20x_dama_*): меню слева, вкладки профиля, иконка SaveConfig.
Шаг — строки через «\n»: первая — что открыть, остальные — действия по порядку.

Правила, по которым сервер засчитывает настройку, — services/scpc_progress и dama_progress:
задание с ними согласовано (зазор между частотами пары больше Carrier search bw + полосы).

У Р-448ТН (С-диапазон, без КА) частоты и адреса станций № 1 и № 2 берутся из задания пары: значения
частотного плана, значения правит преподаватель (services/r448tn_progress.PairAssignment), названия
полей — как на UHP-20X 3.5 (tests/fixtures/r448tn_c_station*).

У РМ № 2 значения берутся из задания группы: значения частотного плана, их правит преподаватель,
план № 1 снят с настроенного рабочего места (services/rm2_progress). Названия полей — как на
UHP-20X 3.5 (tests/fixtures/rm2_*).

У РМ № 3 значения тоже берутся из задания группы: значения частотного плана, их правит
преподаватель, план № 1 снят с настроенного рабочего места (services/rm3_progress). Названия
полей — как на CEL-20X 3.8.1.40 (tests/fixtures/rm3_*). Обучающийся со станциями видит разделы
только модема своего компьютера.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from heimdall_server.schemas.labs import LabTaskOut, LabTaskParam, LabTaskSection
from heimdall_server.services import r448tn_progress as r448tn
from heimdall_server.services import rm2_progress as rm2
from heimdall_server.services import rm3_progress as rm3
from heimdall_server.services.dama_progress import PROFILE_NUMBER as DAMA_PROFILE
from heimdall_server.services.lab_catalog import modems_in_group
from heimdall_server.services.modem_checks import Link, fmt_khz

PAIR_STEP_KHZ = 50_000
# Пара 1 — частоты из примера пособия (рис. 2.6–2.10).
FIRST_HIGH_KHZ = 1_410_000
FIRST_LOW_KHZ = 1_400_000
SYMBOL_RATE_KSPS = 1000
# Уровень передачи −18 dBm, как в пособии: поле «TX level (-dBm)» — два окошка, 18 и 0.
TX_LEVEL_DBM = 18
SCPC_PROFILE = 1


@dataclass(frozen=True)
class TaskModem:
    title: str
    role: str | None  # значение ModemRole, если у занятия есть роли
    is_yours: bool
    serial_number: str | None  # SN из справочника, у станции нужен для Return channel
    address: str | None = None  # адрес, по которому модем опрашивает сервер


@dataclass(frozen=True)
class PairPlan:
    """Частоты, SVLAN и сети пары: «вперёд» — от первого модема (A, центр) ко второму."""

    forward_khz: int | None  # None — через спутник, частоты называет преподаватель
    back_khz: int | None
    svlan_forward: int
    svlan_back: int
    network_first: str  # сеть за первым модемом (A, центр)
    network_second: str  # сеть за вторым модемом (B, станция)


def pair_plan(position: int, link: Link) -> PairPlan:
    offset = (position - 1) * PAIR_STEP_KHZ
    satellite = link.medium == "satellite"
    return PairPlan(
        forward_khz=None if satellite else FIRST_HIGH_KHZ + offset,
        back_khz=None if satellite else FIRST_LOW_KHZ + offset,
        svlan_forward=position * 10 + 1,
        svlan_back=position * 10 + 2,
        network_first=f"192.168.{position * 10 + 1}.0",
        network_second=f"192.168.{position * 10 + 2}.0",
    )


def _khz(value: int | None) -> str:
    return fmt_khz(value) if value is not None else "назовёт преподаватель"


def _digits(value: int | None) -> str:
    """Как вписывать в поле модема: одними цифрами, без пробелов."""
    return str(value) if value is not None else "(частоту назовёт преподаватель)"


def _step(*lines: str) -> str:
    return "\n".join(lines)


APPLY = "Нажмите кнопку Apply под таблицей."
KEEP = "Остальные поля не трогайте."

OPEN_STEP = _step(
    "Откройте веб-интерфейс своего модема",
    "Нажмите ссылку «Ваш модем» выше — откроется браузер со страницей модема.",
    "Слева меню: Overview, Site setup, Profiles, IP routing…",
    "Вверху шапка: Profile, State и лампы DEM1, MOD — по ним видно, что всё заработало.",
)


def _site_step(link: Link) -> str:
    if link.medium == "satellite":
        return _step(
            "Site setup — тракты приёма и передачи",
            "Слева нажмите «Site setup».",
            "LO, Power и SpInv в строках Rx1 и Transmit поставьте так, как скажет преподаватель.",
            APPLY,
        )
    return _step(
        "Site setup — тракты приёма и передачи",
        "Слева нажмите «Site setup».",
        "Строка Rx1: в поле LO (kHz) впишите 0, галки Power и SpInv снимите.",
        "Строка Transmit: в поле LO (kHz) впишите 0, галки Power и SpInv снимите.",
        KEEP,
        APPLY,
    )


def _basic_step(number: int, mode: str) -> str:
    return _step(
        f"Profiles → профиль {number} → вкладка Basic",
        "Слева нажмите «Profiles» — откроется таблица профилей.",
        f"В строке {number} нажмите на ссылку в столбце Mode (там написан режим или none).",
        f"Mode: выберите «{mode}» в выпадающем списке.",
        "Valid: поставьте галку.",
        "Autorun: поставьте галку.",
        APPLY,
        "После Apply вверху появятся вкладки профиля: Basic | TDM/SCPC RX | …",
    )


def _rx_step(frequency_khz: int | None, has_enable: bool, note: str = "") -> str:
    enable = (
        "Блок Demodulator 1: галка Enable должна стоять."
        if has_enable
        else "Блок Demodulator 1: галки Enable у станции нет — так и должно быть."
    )
    return _step(
        f"Вкладка TDM/SCPC RX — приём{note}",
        "Вверху страницы профиля нажмите «TDM/SCPC RX».",
        enable,
        "Input select: RX-1.",
        f"Frequency (kHz): впишите {_digits(frequency_khz)}",
        f"SymRate (kSps): впишите {SYMBOL_RATE_KSPS}",
        "Блок Demodulator 2 и LNB voltage не трогайте.",
        APPLY,
    )


def _tx_step(frequency_khz: int | None, note: str = "") -> str:
    return _step(
        f"Вкладка TDM/SCPC TX — передача{note}",
        "Вверху страницы профиля нажмите «TDM/SCPC TX».",
        f"Frequency (kHz): впишите {_digits(frequency_khz)}",
        f"SymRate (kSps): впишите {SYMBOL_RATE_KSPS}",
        "MODCOD, Pilots, Rolloff не трогайте (Rolloff должен быть 20%).",
        APPLY,
    )


MODULATOR_STEP = _step(
    "Вкладка Modulator — включить передатчик",
    "Вверху страницы профиля нажмите «Modulator».",
    "TX on: поставьте галку.",
    f"TX level (-dBm): в первом окошке {TX_LEVEL_DBM}, во втором 0 (это −{TX_LEVEL_DBM} dBm).",
    "Кнопки ▲▼ рядом не нажимайте.",
    APPLY,
)


def _run_step(number: int, success: str) -> str:
    return _step(
        f"Запустите профиль {number}",
        "В шапке вверху, справа от строки Profile, нажмите круглую стрелку ↺.",
        f"В шапке в строке Profile должно стать «{number}-…», а State — не Identify.",
        "Если не запустился: слева «Profiles», в строке профиля в столбце Run нажмите «*».",
        "Если звёздочки нет — во вкладке Basic не стоит Valid или не нажат Apply.",
        success,
    )


def _routing_steps(network: str, out_svlan: int, in_svlan: int) -> list[str]:
    return [
        _step(
            "IP routing → TX map — куда отправлять данные напарнику",
            "Слева нажмите «IP routing» (раскроется) → «Static» — откроется Routing table.",
            "Под таблицей нажмите ссылку «Add IPv4 TX map».",
            f"Сеть (IP-адрес): {network}, маска: 24.",
            f"SVLAN: {out_svlan}",
            KEEP,
            APPLY,
        ),
        _step(
            "IP routing → SVLAN RX — что принимать от напарника",
            "Снова «IP routing» → «Static».",
            "Под таблицей нажмите ссылку «Add SVLAN RX».",
            f"SVLAN: {in_svlan}",
            APPLY,
            "Старые строки в таблице (от прошлых занятий) не мешают — их можно не удалять.",
        ),
    ]


SAVE_STEP = _step(
    "Сохраните настройки — в самом конце",
    "Когда в шапке горят зелёным DEM1 и MOD: над меню слева нажмите первую иконку",
    "(наведите мышь — подсказка «SaveConfig»).",
    "Без этого после перезагрузки модем всё забудет, а сервер не засчитает последний этап.",
)


def _scpc_section(modem: TaskModem, first: bool, plan: PairPlan, link: Link) -> LabTaskSection:
    tx, rx = (plan.forward_khz, plan.back_khz) if first else (plan.back_khz, plan.forward_khz)
    out_svlan, in_svlan = (
        (plan.svlan_forward, plan.svlan_back) if first else (plan.svlan_back, plan.svlan_forward)
    )
    partner_network = plan.network_second if first else plan.network_first
    return LabTaskSection(
        title=f"Модем «{modem.title}» — SCPC modem",
        params=[
            LabTaskParam(name="Профиль", value=f"{SCPC_PROFILE}, SCPC modem"),
            LabTaskParam(name="Частота передачи (TX)", value=_khz(tx)),
            LabTaskParam(name="Частота приёма (RX)", value=_khz(rx)),
            LabTaskParam(name="SymRate TX и RX", value=f"{SYMBOL_RATE_KSPS} кСимв/с"),
            LabTaskParam(
                name="SVLAN к напарнику / от напарника", value=f"{out_svlan} / {in_svlan}"
            ),
        ],
        steps=[
            OPEN_STEP,
            _site_step(link),
            _basic_step(SCPC_PROFILE, "SCPC modem"),
            _rx_step(rx, has_enable=True),
            _tx_step(tx),
            MODULATOR_STEP,
            _run_step(
                SCPC_PROFILE,
                "Когда напарник тоже настроит модем, загорится DEM1 — вы принимаете его.",
            ),
            *_routing_steps(partner_network, out_svlan, in_svlan),
            SAVE_STEP,
        ],
    )


def _station_serial(station: TaskModem | None) -> str:
    serial = station.serial_number if station else None
    if serial and serial.isdigit():
        return serial[-5:]
    return "последние 5 цифр SN станции (Overview на её модеме)"


def _hub_section(
    modem: TaskModem, station: TaskModem | None, plan: PairPlan, link: Link
) -> LabTaskSection:
    serial = _station_serial(station)
    return LabTaskSection(
        title=f"Модем «{modem.title}» — центр, DAMA hub",
        params=[
            LabTaskParam(name="Профиль", value=f"{DAMA_PROFILE}, DAMA hub"),
            LabTaskParam(name="TDM TX — прямой канал", value=_khz(plan.forward_khz)),
            LabTaskParam(name="RX и Return channel — обратный", value=_khz(plan.back_khz)),
            LabTaskParam(name="SymRate", value=f"{SYMBOL_RATE_KSPS} кСимв/с"),
            LabTaskParam(name="Serial number станции", value=serial),
            LabTaskParam(
                name="SVLAN к станции / от станции",
                value=f"{plan.svlan_forward} / {plan.svlan_back}",
            ),
        ],
        steps=[
            OPEN_STEP,
            _site_step(link),
            _basic_step(DAMA_PROFILE, "DAMA hub"),
            _rx_step(plan.back_khz, has_enable=True, note=" станции (обратный канал)"),
            _tx_step(plan.forward_khz, note=" к станции (прямой канал)"),
            MODULATOR_STEP,
            _step(
                "Вкладка Return channel 1 — разрешить станции передавать",
                "Вверху страницы профиля нажмите «Return channel 1».",
                "Station number: впишите 1",
                f"Serial number: {serial}",
                f"Frequency (kHz): впишите {_digits(plan.back_khz)}",
                f"SymRate (kSps): впишите {SYMBOL_RATE_KSPS}",
                "Rolloff: 20%.",
                f"TX level (-dBm): в первом окошке {TX_LEVEL_DBM}, во втором 0.",
                "TX mode: ON",
                KEEP,
                APPLY,
            ),
            _run_step(
                DAMA_PROFILE,
                "Загорится MOD — центр передаёт. Когда станция подключится, загорится DEM1.",
            ),
            *_routing_steps(plan.network_second, plan.svlan_forward, plan.svlan_back),
            SAVE_STEP,
        ],
    )


def _station_section(modem: TaskModem, plan: PairPlan, link: Link) -> LabTaskSection:
    return LabTaskSection(
        title=f"Модем «{modem.title}» — станция, DAMA station",
        params=[
            LabTaskParam(name="Профиль", value=f"{DAMA_PROFILE}, DAMA station"),
            LabTaskParam(name="RX — прямой канал центра", value=_khz(plan.forward_khz)),
            LabTaskParam(name="SymRate", value=f"{SYMBOL_RATE_KSPS} кСимв/с"),
            LabTaskParam(name="Передача", value="задаёт центр в Return channel"),
            LabTaskParam(
                name="SVLAN к центру / от центра",
                value=f"{plan.svlan_back} / {plan.svlan_forward}",
            ),
        ],
        steps=[
            OPEN_STEP,
            _step(
                "Скажите напарнику (центру) серийный номер своего модема",
                "Слева нажмите «Overview» — там строка с SN (серийный номер).",
                "Напарнику нужны последние 5 цифр — он впишет их в Return channel 1.",
                "Без этого центр не разрешит вашему модему передавать.",
            ),
            _site_step(link),
            _basic_step(DAMA_PROFILE, "DAMA station"),
            _rx_step(plan.forward_khz, has_enable=False, note=" центра (прямой канал)"),
            _step(
                "Передача — настраивать не нужно",
                "Вкладок TDM/SCPC TX и Modulator у станции нет: частоту и разрешение передавать",
                "станции даёт центр. Вкладки TLC и TDM ACM не трогайте.",
            ),
            _run_step(
                DAMA_PROFILE,
                "Сначала загорится DEM1 — станция приняла центр. Потом MOD — центр разрешил "
                "передавать. Если MOD не горит — проверьте с напарником Return channel 1.",
            ),
            *_routing_steps(plan.network_first, plan.svlan_back, plan.svlan_forward),
            SAVE_STEP,
        ],
    )


R448TN_STATION_ROLES = {"station1": 1, "station2": 2}


def station_numbers(modems: Sequence[TaskModem]) -> list[int]:
    """Номер станции Р-448ТН каждого модема пары: по роли, а без ролей — по порядку в паре."""
    numbers = [R448TN_STATION_ROLES.get(m.role or "", 0) for m in modems]
    return numbers if sorted(numbers) == [1, 2] else [1, 2]


def _r448tn_section(
    modem: TaskModem, number: int, assignment: r448tn.PairAssignment
) -> LabTaskSection:
    station = r448tn.station_plan(number, assignment)
    other = r448tn.station_plan(3 - number, assignment)
    prefix = r448tn.PREFIX
    return LabTaskSection(
        title=f"Модем «{modem.title}» — станция № {number}",
        params=[
            LabTaskParam(name="Transmit LO", value=f"{fmt_khz(r448tn.TX_LO_KHZ)}, SpInv снят"),
            LabTaskParam(name="Rx1 LO", value=f"{fmt_khz(r448tn.RX_LO_KHZ)}, SpInv отмечен"),
            LabTaskParam(
                name="Power (питание)", value="LNB (Rx1) включено, BUC (Transmit) выключено"
            ),
            LabTaskParam(name="10MHz", value="Rx1 выключена, Transmit включена"),
            LabTaskParam(name="Carrier search bw", value=f"{r448tn.SEARCH_BW_KHZ} кГц"),
            LabTaskParam(name="Частота приёма (RX)", value=fmt_khz(station.rx_khz)),
            LabTaskParam(name="Частота передачи (TX)", value=fmt_khz(station.tx_khz)),
            LabTaskParam(name="SymRate RX и TX", value=f"{r448tn.SYMBOL_RATE_KSPS} кСимв/с"),
            LabTaskParam(name="MODCOD передачи", value=r448tn.TX_MODCOD),
            LabTaskParam(
                name="C/N у корреспондента",
                value=f"{r448tn.CN_MIN_DB:.0f}–{r448tn.CN_MAX_DB:.0f} дБ (подобрать TX level)",
            ),
            LabTaskParam(name="IP address модема", value=f"{station.ip_address} /{prefix}"),
            LabTaskParam(
                name="TX map",
                value=f"{station.tx_map_network} /{prefix} → SVLAN {station.tx_map_svlan}",
            ),
            LabTaskParam(name="SVLAN RX", value=str(station.svlan_rx)),
            LabTaskParam(
                name="ПК обучающегося",
                value=f"{station.pc_address} /{prefix}, шлюз {station.ip_address}",
            ),
        ],
        steps=[
            OPEN_STEP,
            _step(
                "Site setup — тракты С-диапазона",
                "Слева нажмите «Site setup».",
                f"Строка Rx1: LO (kHz) {r448tn.RX_LO_KHZ}, галки Power (питание LNB) и SpInv "
                "поставьте, галку 10MHz снимите.",
                f"Строка Transmit: LO (kHz) {r448tn.TX_LO_KHZ}, галку 10MHz поставьте, "
                "галки Power (питание BUC) и SpInv снимите.",
                f"Carrier search bw (+/- kHz): {r448tn.SEARCH_BW_KHZ}",
                KEEP,
                APPLY,
            ),
            _basic_step(SCPC_PROFILE, "SCPC modem"),
            _step(
                "Вкладка TDM/SCPC RX — приём (Rx1)",
                "Вверху страницы профиля нажмите «TDM/SCPC RX».",
                "Блок Demodulator 1: галка Enable должна стоять.",
                f"Input select: {r448tn.RX_INPUT}.",
                f"Frequency (kHz): впишите {station.rx_khz}",
                f"SymRate (kSps): впишите {r448tn.SYMBOL_RATE_KSPS}",
                "Блок Demodulator 2 и LNB voltage не трогайте.",
                APPLY,
            ),
            _step(
                "Вкладка TDM/SCPC TX — передача",
                "Вверху страницы профиля нажмите «TDM/SCPC TX».",
                f"Frequency (kHz): впишите {station.tx_khz}",
                f"SymRate (kSps): впишите {r448tn.SYMBOL_RATE_KSPS}",
                f"MODCOD: выберите {r448tn.TX_MODCOD}.",
                KEEP,
                APPLY,
            ),
            _step(
                "Вкладка Modulator — включить передатчик и подобрать уровень",
                "Вверху страницы профиля нажмите «Modulator».",
                "TX on: поставьте галку, нажмите Apply.",
                "TX level (-dBm) подберите вместе с корреспондентом: смотрите C/N у него",
                "(Overview его модема, строка Demodulator-1). Нужно "
                f"{r448tn.CN_MIN_DB:.0f}–{r448tn.CN_MAX_DB:.0f} дБ.",
                f"C/N выше {r448tn.CN_MAX_DB:.0f} дБ — увеличьте число (передача тише), ниже "
                f"{r448tn.CN_MIN_DB:.0f} дБ — уменьшите. После каждого изменения — Apply.",
            ),
            _step(
                "Вкладки TLC и TDM ACM — не включать",
                "Галки TLC enable (вкладка TLC) и ACM enable (вкладка TDM ACM) не ставьте:",
                "уровень и MODCOD должны оставаться такими, как заданы выше.",
            ),
            _run_step(
                SCPC_PROFILE,
                "Когда корреспондент тоже настроит модем, загорится DEM1 — вы принимаете его.",
            ),
            _step(
                "IP routing — адрес модема, TX map и SVLAN RX",
                "Слева нажмите «IP routing» — откроется Routing table.",
                f"Ссылка «Add IP address»: {station.ip_address}, маска {prefix}. {APPLY}",
                f"Ссылка «Add TX map»: сеть {station.tx_map_network}, маска {prefix}, "
                f"SVLAN {station.tx_map_svlan}. {APPLY}",
                f"Ссылка «Add SVLAN RX»: SVLAN {station.svlan_rx}. {APPLY}",
                f"Адрес {modem.address or station.server_address} в таблице не удаляйте: по "
                "нему сервер опрашивает модем и открывается его веб-интерфейс.",
            ),
            _step(
                "Адрес ПК обучающегося",
                f"В настройках сетевой карты ПК: IP {station.pc_address}, маска 255.255.255.0, "
                f"шлюз {station.ip_address}.",
                f"Проверка связи: ping {other.pc_address} (ПК корреспондента).",
            ),
        ],
    )


RM2_PROFILE = 1
RM2_CN_RANGE = f"{rm2.CN_MIN_DB:.0f}–{rm2.CN_MAX_DB:.0f} дБ"
RM2_PC_LAN2 = {
    rm2.HUB: ("ПК5", "10.10.10.155"),
    rm2.INROUTE: ("ПК5", "10.10.10.155"),
    rm2.STATION1: ("ПК7", "10.10.10.153"),
    rm2.STATION2: ("ПК6", "10.10.10.154"),
}


def _rm2_site_step(role: rm2.Rm2Role) -> str:
    transmit = (
        f"Строка Transmit: LO (kHz) {r448tn.TX_LO_KHZ}, галку 10MHz поставьте, "
        "галки Power (питание BUC) и SpInv снимите."
        if role.transmits
        else "Строку Transmit не настраивайте: inroute не передаёт, галку Power оставьте снятой."
    )
    return _step(
        "Site setup — тракты С-диапазона",
        "Слева нажмите «Site setup».",
        f"Строка Rx1: LO (kHz) {r448tn.RX_LO_KHZ}, галки Power (питание LNB) и SpInv "
        "поставьте, галку 10MHz снимите.",
        transmit,
        f"Carrier search bw (+/- kHz): {r448tn.SEARCH_BW_KHZ}",
        KEEP,
        APPLY,
    )


def _rm2_rx_step(values: rm2.RoleValues) -> str:
    return _step(
        "Вкладка TDM/SCPC RX — приём",
        "Вверху страницы профиля нажмите «TDM/SCPC RX».",
        "Input select: RX-1.",
        f"Frequency (kHz): впишите {values.rx_khz}",
        f"SymRate (kSps): впишите {values.rx_symbol_rate_ksps}",
        "Блок Demodulator 2 и LNB voltage не трогайте.",
        APPLY,
    )


def _rm2_forward_steps(tx_khz: int) -> list[str]:
    return [
        _step(
            "Вкладка TDM/SCPC TX — прямой канал к станциям",
            "Вверху страницы профиля нажмите «TDM/SCPC TX».",
            f"Frequency (kHz): впишите {tx_khz}",
            f"SymRate (kSps): впишите {rm2.FORWARD_SYMBOL_RATE_KSPS}",
            f"MODCOD: выберите {rm2.TX_MODCOD}.",
            KEEP,
            APPLY,
        ),
        _step(
            "Вкладка Modulator — включить передатчик и подобрать уровень",
            "Вверху страницы профиля нажмите «Modulator».",
            "TX on: поставьте галку, нажмите Apply.",
            "TX level (-dBm) подберите вместе со станциями: смотрите C/N на их модемах "
            f"(Overview, строка Demodulator-1). Нужно {RM2_CN_RANGE}.",
            "C/N выше нормы — увеличьте число (передача тише), ниже — уменьшите. "
            "После каждого изменения — Apply.",
        ),
    ]


def _rm2_return_step(link: rm2.ReturnLink, station: TaskModem, tx_khz: int) -> str:
    return _step(
        f"Вкладка Return channel 1 — разрешить передавать станции «{station.title}»",
        "Вверху страницы профиля нажмите «Return channel 1».",
        f"Station number: впишите {link.station_number}",
        f"Serial number: {_station_serial(station)}",
        f"Frequency (kHz): впишите {tx_khz}",
        f"SymRate (kSps): впишите {rm2.RETURN_SYMBOL_RATE_KSPS}",
        "TX level (-dBm) подберите по C/N на этом модеме (Overview, строка Demodulator-1): "
        f"нужно {RM2_CN_RANGE}.",
        "TX mode: ON",
        KEEP,
        APPLY,
    )


def _rm2_routing_step(values: rm2.RoleValues) -> str:
    prefix = rm2.PREFIX
    return _step(
        "IP routing — адрес модема, TX map и SVLAN RX",
        "Слева нажмите «IP routing» — откроется Routing table.",
        f"Ссылка «Add IP address»: {values.ip_address}, маска {prefix}. {APPLY}",
        *(
            f"Ссылка «Add TX map»: сеть {network}, маска {prefix}, SVLAN {svlan}. {APPLY}"
            for network, svlan in values.tx_maps
        ),
        f"Ссылка «Add SVLAN RX»: SVLAN {values.svlan_rx}. {APPLY}",
        f"Адрес из {rm2.MANAGEMENT_SUBNET} не удаляйте: это управляющий адрес модема, по нему "
        "сервер опрашивает модем и открывается его веб-интерфейс.",
    )


def _rm2_section(
    modem: TaskModem,
    role: rm2.Rm2Role,
    by_role: Mapping[str, TaskModem],
    assignment: rm2.Rm2Assignment,
) -> LabTaskSection:
    values = rm2.role_values(role, assignment)
    shared_pc = role in (rm2.HUB, rm2.INROUTE)
    pc_node = assignment.hub if shared_pc else getattr(assignment, role.field)
    pc, management_ip = RM2_PC_LAN2[role]
    # Обратный канал, который этот модем принимает (центр, inroute) или передаёт (станции).
    received = next((link for link in rm2.RETURN_LINKS if link.receiver is role), None)
    sent = next((link for link in rm2.RETURN_LINKS if link.station is role), None)
    params = [
        LabTaskParam(name="Профиль", value=f"{RM2_PROFILE}, {role.mode}"),
        LabTaskParam(
            name="Управляющий адрес",
            value=f"из {rm2.MANAGEMENT_SUBNET}, уже стоит на модеме — не удаляйте",
        ),
        LabTaskParam(name="Rx1 LO", value=f"{fmt_khz(r448tn.RX_LO_KHZ)}, SpInv отмечен"),
        LabTaskParam(name="Carrier search bw", value=f"{r448tn.SEARCH_BW_KHZ} кГц"),
        LabTaskParam(
            name="Частота приёма (RX)",
            value=f"{fmt_khz(values.rx_khz)}, {values.rx_symbol_rate_ksps} кСимв/с",
        ),
    ]
    if role is rm2.HUB:
        params.append(
            LabTaskParam(
                name="Прямой канал (TX)",
                value=f"{fmt_khz(assignment.hub.tx_khz)}, {rm2.FORWARD_SYMBOL_RATE_KSPS} кСимв/с, "
                f"{rm2.TX_MODCOD}",
            )
        )
    if received is not None:
        params.append(
            LabTaskParam(
                name="Return channel 1",
                value=f"станция № {received.station_number}, "
                f"{fmt_khz(rm2.link_tx_khz(received, assignment))}, "
                f"{rm2.RETURN_SYMBOL_RATE_KSPS} кСимв/с",
            )
        )
    if sent is not None:
        params.append(
            LabTaskParam(
                name="Передача",
                value=f"{fmt_khz(rm2.link_tx_khz(sent, assignment))} — задаёт "
                f"{sent.receiver.title} в Return channel",
            )
        )
    params += [
        LabTaskParam(name="C/N на приёме", value=RM2_CN_RANGE),
        LabTaskParam(name="IP address модема", value=f"{values.ip_address} /{rm2.PREFIX}"),
        *(
            LabTaskParam(name="TX map", value=f"{network} /{rm2.PREFIX} → SVLAN {svlan}")
            for network, svlan in values.tx_maps
        ),
        LabTaskParam(name="SVLAN RX", value=str(values.svlan_rx)),
        LabTaskParam(name=f"{pc}, LAN2 — управляющий IP", value=f"{management_ip} /{rm2.PREFIX}"),
        LabTaskParam(
            name=f"{pc}, LAN2 — IP для работы",
            value=f"{pc_node.pc_address} /{rm2.PREFIX}, шлюз {pc_node.ip_address}",
        ),
    ]
    steps = [
        OPEN_STEP,
        _rm2_site_step(role),
        _basic_step(RM2_PROFILE, role.mode),
        _rm2_rx_step(values),
    ]
    if role is rm2.HUB:
        steps += _rm2_forward_steps(assignment.hub.tx_khz)
    if received is not None:
        steps.append(
            _rm2_return_step(
                received, by_role[received.station.key], rm2.link_tx_khz(received, assignment)
            )
        )
    if sent is not None:
        steps.append(
            _step(
                "Передача — настраивать не нужно",
                "Вкладок TDM/SCPC TX и Modulator у станции нет: частоту и уровень задаёт "
                f"{sent.receiver.title} в Return channel.",
                f"Скажите напарнику на «{by_role[sent.receiver.key].title}» последние 5 цифр SN "
                "своего модема (слева «Overview»), без них передача не будет разрешена.",
            )
        )
    success = {
        rm2.HUB.key: "MOD — центр передаёт. Когда поднимется станция № 1, загорится DEM1.",
        rm2.INROUTE.key: "Когда поднимется станция № 2, загорится DEM1. MOD у inroute не горит,"
        " он только принимает.",
    }.get(role.key, "Сначала загорится DEM1 — станция приняла центр, затем MOD — она передаёт.")
    steps += [_run_step(RM2_PROFILE, success), _rm2_routing_step(values), SAVE_STEP]
    shared_note = ("ПК5 общий для центра и inroute, настройте его один раз.",) if shared_pc else ()
    steps.append(
        _step(
            f"Адрес {pc}, LAN2",
            *shared_note,
            f"На LAN2 сохраните управляющий IP {management_ip} /{rm2.PREFIX}.",
            f"На том же интерфейсе добавьте IP {pc_node.pc_address}, маска 255.255.255.0, "
            f"шлюз {pc_node.ip_address}.",
        )
    )
    return LabTaskSection(
        title=f"Модем «{modem.title}» — {role.title}, режим {role.mode}", params=params, steps=steps
    )


def _rm2_task(
    position: int, modems: Sequence[TaskModem], assignment: rm2.Rm2Assignment
) -> LabTaskOut:
    roles = rm2.roles_of([modem.role for modem in modems])
    by_role = {role.key: modem for modem, role in zip(modems, roles, strict=True)}
    return LabTaskOut(
        goal=(
            f"Группа {position}: связь «точка-многоточка». Центр передаёт обеим станциям прямой "
            "канал; станцию № 1 принимает центр, станцию № 2 — inroute. Модемы: "
            + ", ".join(
                f"«{modem.title}» ({role.title})" for modem, role in zip(modems, roles, strict=True)
            )
            + ". Настройте свой модем: делайте шаги по порядку, после каждого — Apply."
        ),
        sections=[
            _rm2_section(modem, role, by_role, assignment)
            for modem, role in zip(modems, roles, strict=True)
            if modem.is_yours
        ],
    )


RM3_PROFILE = 1
RM3_APPLY_ABOVE = "Нажмите кнопку Apply над таблицей каналов."


def _rm3_site_step(plan: rm3.Rm3Plan) -> str:
    return _step(
        "Site setup — тракты и полоса поиска",
        "Слева нажмите «Site setup».",
        f"Строка Rx1: LO (kHz) {plan.rx_lo_khz}, галки 10MHz и SpInv снимите.",
        f"Строка Transmit: LO (kHz) {plan.tx_lo_khz}, галки 10MHz и SpInv снимите.",
        "Галки Power не трогайте.",
        f"Блок Carrier search bw, строка SCPC mode: впишите {plan.search_bw_khz}",
        KEEP,
        APPLY,
    )


def _rm3_rx_step(plan: rm3.Rm3Plan, note: str) -> str:
    return _step(
        f"Вкладка TDM/SCPC RX — приём{note}",
        "Вверху страницы профиля нажмите «TDM/SCPC RX».",
        f"Блок Demodulator 1, Input select: {plan.rx_input}.",
        f"Frequency (kHz): впишите {plan.forward_rx_khz}",
        f"SymRate (kSps): впишите {plan.forward_symbol_rate_ksps}",
        "Input gain, Slice и LNB voltage не трогайте.",
        APPLY,
    )


def _rm3_modulator_step(values: rm3.RoleValues) -> str:
    return _step(
        "Вкладка Modulator — включить передатчик",
        "Вверху страницы профиля нажмите «Modulator».",
        "TX on: поставьте галку.",
        f"TX level (-dBm): в первом окошке {values.tx_level_db}, во втором 0. "
        "Кнопки ▲▼ рядом не нажимайте.",
        APPLY,
    )


def _rm3_hub_tx_step(plan: rm3.Rm3Plan) -> str:
    return _step(
        "Вкладка TDM/SCPC TX — прямой канал к станциям",
        "Вверху страницы профиля нажмите «TDM/SCPC TX».",
        f"Frequency (kHz): впишите {plan.forward_tx_khz}",
        f"SymRate (kSps): впишите {plan.forward_symbol_rate_ksps}",
        f"MODCOD: выберите {plan.forward_modcod}.",
        "Pilots: галку снимите.",
        f"Rolloff: {plan.forward_rolloff_percent}%.",
        KEEP,
        APPLY,
    )


def _rm3_hub_tlc_step(values: rm3.RoleValues, plan: rm3.Rm3Plan) -> str:
    return _step(
        "Вкладка TLC — автоматическая регулировка уровня",
        "Вверху страницы профиля нажмите «TLC».",
        "TLC enable: поставьте галку.",
        f"Max TLC TX level (-dBm): впишите {values.tlc_max_level_db}",
        "Net(0)-Own(16) strategy и Avg(0)-Min(16) strategy не трогайте.",
        f"Desired C/N on local hub/SCPC side: впишите {plan.hub_desired_cn_db} — "
        f"это C/N станций на центре, норма {rm3.CN_ON_HUB_RANGE}.",
        f"Desired C/N on stations side: впишите {plan.stations_desired_cn_db} — "
        f"это C/N центра на станциях, норма {rm3.CN_ON_STATION_RANGE}.",
        APPLY,
        "Уровень держит TLC, руками TX level не подбирайте. Если C/N выйдет из нормы, поправьте "
        "эти два поля и снова нажмите Apply.",
    )


def _rm3_tdma_steps(plan: rm3.Rm3Plan, *, solo: bool = False) -> list[str]:
    channels = [
        f"Строка {channel.number}: On отмечено, RX frq {channel.rx_khz}, TX frq {channel.tx_khz}."
        for channel in plan.tdma_channels
    ]
    last = plan.tdma_channels[-1].number
    return [
        _step(
            "Вкладка TDMA RF — обратные каналы станций",
            "Вверху страницы профиля, вторая строка вкладок, нажмите «TDMA RF».",
            f"SymRate (kSps): впишите {plan.tdma_symbol_rate_ksps}",
            f"MODCOD: выберите {plan.tdma_modcod}.",
            "Галки Rolloff 5% и Use enhanced LDPC tables оставьте снятыми.",
            "В таблице каналов:",
            *channels,
            "Галка On в строке 1 всегда стоит, её не изменить.",
            f"Строки с {last + 1} по 16: галку On снимите.",
            RM3_APPLY_ABOVE,
        ),
        _step(
            "Вкладка TDMA prot — протокол TDMA",
            "Вверху страницы профиля нажмите «TDMA prot».",
            f"Inroute number: впишите {plan.tdma_inroute_number}",
            f"Frame length (slots): впишите {plan.tdma_frame_length}",
            f"Slot size: впишите {plan.tdma_slot_size}",
            f"Stations: впишите {plan.tdma_stations}",
            "Do not check for stations: поставьте галку. "
            + (
                "Серийные номера в Network → Stations для одиночной практики не вводите."
                if solo
                else "Разрешённый список Network → Stations заполните отдельно последним "
                "шагом задания центра."
            ),
            APPLY,
        ),
        _step(
            "Вкладка TDMA ACM — адаптивный выбор MODCOD",
            "Вверху страницы профиля нажмите «TDMA ACM».",
            "ACM enable: поставьте галку. Mode не трогайте.",
            f"В столбце Active должны быть отмечены {', '.join(plan.tdma_acm_modcods)}.",
            "Если галки там не такие и их можно изменить — исправьте. Значения Threshold не "
            "трогайте.",
            APPLY,
        ),
    ]


def _rm3_routing_step(values: rm3.RoleValues, modem: TaskModem) -> str:
    prefix = rm3.PREFIX
    return _step(
        "IP routing — адрес модема, TX map и SVLAN RX",
        "Слева нажмите «IP routing» (раскроется) → «Static» — откроется Routing table.",
        f"Ссылка «Add IPv4 address»: {values.ip_address}, маска {prefix}. {APPLY}",
        *(
            f"Ссылка «Add IPv4 TX map»: сеть {network}, маска {prefix}, SVLAN {svlan}. {APPLY}"
            for network, svlan in values.tx_maps
        ),
        *(f"Ссылка «Add SVLAN RX»: SVLAN {svlan}. {APPLY}" for svlan in values.svlan_rx),
        f"Адрес {modem.address or '10.10.10.x'} в таблице не удаляйте: по нему сервер опрашивает "
        "модем и открывается его веб-интерфейс.",
    )


def _rm3_pc_step(role: rm3.Rm3Role, values: rm3.RoleValues) -> str:
    who = "ПК центра" if role is not rm3.HUB else "ПК станций"
    pings = ", ".join(f"ping {target}" for target in values.ping_targets)
    return _step(
        "Адрес этого компьютера и проверка связи",
        f"В настройках сетевой карты добавьте IP {values.pc_address}, маска 255.255.255.0, "
        f"шлюз {values.gateway}.",
        "Прежний адрес компьютера оставьте: добавляйте новый рядом с ним (свойства IPv4 → "
        "«Дополнительно»), иначе пропадут веб-интерфейс модема и это приложение.",
        f"Когда обе стороны настроены, в командной строке: {pings} ({who}).",
    )


RM3_SAVE_STEP = _step(
    "Сохраните настройки — в самом конце",
    "Над меню слева нажмите первую иконку (наведите мышь — подсказка «SaveConfig»).",
    "Без этого после перезагрузки модем всё забудет.",
)


def _rm3_params(role: rm3.Rm3Role, values: rm3.RoleValues, plan: rm3.Rm3Plan) -> list[LabTaskParam]:
    prefix = rm3.PREFIX
    params = [
        LabTaskParam(name="Профиль", value=f"{RM3_PROFILE}, {role.mode}"),
        LabTaskParam(name="Rx1 LO", value=f"{fmt_khz(plan.rx_lo_khz)}, SpInv и 10MHz сняты"),
        LabTaskParam(name="Transmit LO", value=f"{fmt_khz(plan.tx_lo_khz)}, SpInv и 10MHz сняты"),
        LabTaskParam(name="Carrier search bw", value=f"{plan.search_bw_khz} кГц"),
        LabTaskParam(
            name="Приём (RX)",
            value=f"{plan.rx_input}, {fmt_khz(plan.forward_rx_khz)}, "
            f"{plan.forward_symbol_rate_ksps} кСимв/с",
        ),
    ]
    if role is rm3.HUB:
        params.append(
            LabTaskParam(
                name="Прямой канал (TX)",
                value=f"{fmt_khz(plan.forward_tx_khz)}, {plan.forward_symbol_rate_ksps} кСимв/с, "
                f"{plan.forward_modcod}",
            )
        )
    params += [
        LabTaskParam(name="TX level", value=f"−{values.tx_level_db} dBm, TX on"),
        LabTaskParam(
            name="TLC", value=f"включён, Max TLC TX level {values.tlc_max_level_db} (-dBm)"
        ),
    ]
    if role is rm3.HUB:
        params += [
            LabTaskParam(
                name="TDMA RF",
                value=f"{plan.tdma_symbol_rate_ksps} кСимв/с, {plan.tdma_modcod}",
            ),
            *(
                LabTaskParam(
                    name=f"Канал TDMA {channel.number}",
                    value=f"RX {fmt_khz(channel.rx_khz)}, TX {fmt_khz(channel.tx_khz)}",
                )
                for channel in plan.tdma_channels
            ),
            LabTaskParam(
                name="TDMA prot",
                value=f"Inroute {plan.tdma_inroute_number}, Frame {plan.tdma_frame_length}, "
                f"Slot {plan.tdma_slot_size}, Stations {plan.tdma_stations}",
            ),
            LabTaskParam(name="TDMA ACM", value=", ".join(plan.tdma_acm_modcods)),
        ]
    params += [
        LabTaskParam(name="C/N станций на центре", value=rm3.CN_ON_HUB_RANGE),
        LabTaskParam(name="C/N центра на станциях", value=rm3.CN_ON_STATION_RANGE),
        LabTaskParam(name="IP address модема", value=f"{values.ip_address} /{prefix}"),
        *(
            LabTaskParam(name="TX map", value=f"{network} /{prefix} → SVLAN {svlan}")
            for network, svlan in values.tx_maps
        ),
        LabTaskParam(name="SVLAN RX", value=", ".join(str(svlan) for svlan in values.svlan_rx)),
        LabTaskParam(name="ПК", value=f"{values.pc_address} /{prefix}, шлюз {values.gateway}"),
    ]
    return params


def _rm3_section(
    modem: TaskModem,
    role: rm3.Rm3Role,
    plan: rm3.Rm3Plan,
    stations: Sequence[TaskModem],
) -> LabTaskSection:
    values = rm3.role_values(role, plan)
    steps = [OPEN_STEP]
    if role is rm3.HUB:
        steps += [
            _step(
                "Вы настраиваете первым",
                "Станции заработают, только когда центр запущен и передаёт. Напарник будет ждать "
                "вашего прямого канала.",
            ),
            _rm3_site_step(plan),
            _basic_step(RM3_PROFILE, role.mode),
            _rm3_rx_step(plan, ""),
            _rm3_hub_tx_step(plan),
            _rm3_modulator_step(values),
            _rm3_hub_tlc_step(values, plan),
            *_rm3_tdma_steps(plan),
            _run_step(
                RM3_PROFILE,
                "Загорятся MOD и DEM1 — центр передаёт и принимает свой прямой канал.",
            ),
        ]
    else:
        steps += [
            _step(
                "Сначала центр",
                "Станция зависит от центра: она войдёт в сеть, только когда центр запущен и "
                "передаёт. Настраивать её можно уже сейчас, но связь появится позже.",
                "Сообщите напарнику на центре последние 5 цифр SN своего модема: он внесёт "
                "станцию в разрешённый список Network → Stations. Return channel здесь нет.",
            ),
            _rm3_site_step(plan),
            _basic_step(RM3_PROFILE, role.mode),
            _rm3_rx_step(plan, " прямого канала центра"),
            _step(
                "Передача — вкладок TDM/SCPC TX и TDMA у станции нет",
                "Каналы и скорость передачи задаёт центр на своей вкладке TDMA RF.",
            ),
            _rm3_modulator_step(values),
            _step(
                "Вкладка TLC — автоматическая регулировка уровня",
                "Вверху страницы профиля нажмите «TLC».",
                "TLC enable: поставьте галку.",
                f"Max TLC TX level (-dBm): впишите {values.tlc_max_level_db}",
                APPLY,
                "Уровень держит TLC, руками TX level не подбирайте. "
                f"Норма C/N центра на этой станции {rm3.CN_ON_STATION_RANGE}, станции на центре "
                f"{rm3.CN_ON_HUB_RANGE}. Если C/N вне нормы, Desired C/N правит напарник на "
                "вкладке TLC центра.",
            ),
            _run_step(
                RM3_PROFILE,
                "Сначала загорится DEM1 — станция приняла центр. Затем MOD и State Operation — "
                "станция в сети.",
            ),
        ]
    steps += [_rm3_routing_step(values, modem), _rm3_pc_step(role, values), RM3_SAVE_STEP]
    params = _rm3_params(role, values, plan)
    if role is rm3.HUB:
        serials = [f"«{station.title}»: {_station_serial(station)}" for station in stations]
        params += [
            LabTaskParam(
                name="Network → Stations: Size (stations)", value=str(rm3.STATION_TABLE_SIZE)
            ),
            LabTaskParam(
                name="Разрешённые станции: последние 5 цифр SN, On", value="; ".join(serials)
            ),
        ]
        steps.append(
            _step(
                "Network → Stations — внесите станции в разрешённый список",
                f"В меню Network откройте Stations. В Table parameters задайте Size (stations) = "
                f"{rm3.STATION_TABLE_SIZE} и нажмите Change.",
                "По очереди выберите строки 1, 2 и 3. В Station edit укажите Number строки, "
                "отметьте On, в SN внесите последние 5 цифр серийного номера станции. "
                "После каждой станции нажимайте Apply.",
                *serials,
                "Проверьте, что все три SN видны в таблице и у них стоит «+» в колонке On. "
                "Выполните Save config.",
            )
        )
    return LabTaskSection(
        title=f"Модем «{modem.title}» — {role.title}, режим {role.mode}",
        params=params,
        steps=steps,
    )


def _rm3_task(position: int, modems: Sequence[TaskModem], plan: rm3.Rm3Plan) -> LabTaskOut:
    roles = rm3.roles_of([modem.role for modem in modems])
    stations = [modem for modem, role in zip(modems, roles, strict=True) if role in rm3.STATIONS]
    return LabTaskOut(
        goal=(
            f"Группа {position}: связь «звезда». Центр передаёт станциям прямой канал TDM, станции "
            "отвечают обратными каналами TDMA. Модемы: "
            + ", ".join(
                f"«{modem.title}» ({role.title})" for modem, role in zip(modems, roles, strict=True)
            )
            + ". Сначала настраивается центр. Делайте шаги по порядку, после каждого — Apply."
        ),
        sections=[
            _rm3_section(modem, role, plan, stations)
            for modem, role in zip(modems, roles, strict=True)
            if modem.is_yours
        ],
    )


def build_solo_task(
    topology: str | None,
    modem: TaskModem,
    frequency_plan: int | None,
    assignment: r448tn.PairAssignment | rm2.Rm2Assignment | rm3.Rm3Assignment,
) -> LabTaskOut:
    """Задание только на локальные настройки, без запуска передачи и действий напарника."""
    profile: int
    steps = [
        _step("Откройте веб-интерфейс своего модема", "Нажмите ссылку «Ваш модем» выше."),
        _step(
            "Передача выключена",
            "Если у роли есть вкладка Modulator, снимите галку TX on. "
            "Если у роли есть Return channel 1, оставьте TX mode выключенным. "
            "Не включайте передачу ни на одном этапе.",
        ),
    ]
    if topology == "r448tn" and isinstance(assignment, r448tn.PairAssignment):
        number = R448TN_STATION_ROLES[modem.role or ""]
        profile = SCPC_PROFILE
        section = _r448tn_section(modem, number, assignment)
        params = [
            LabTaskParam(name="Профиль", value=f"{profile}, SCPC modem"),
            *(param for param in section.params if param.name != "C/N у корреспондента"),
        ]
        steps += [
            _step("Site setup — настройте гетеродины, питание и полосу поиска по таблице."),
            _basic_step(profile, "SCPC modem"),
            _step("TDM/SCPC RX и TX — задайте приём и передачу по таблице, не включая TX."),
            _step(
                "IP routing — добавьте адрес модема, TX map и SVLAN RX по таблице. "
                "Управляющий адрес не удаляйте."
            ),
        ]
        title = section.title
    elif topology == rm2.TOPOLOGY and isinstance(assignment, rm2.Rm2Assignment):
        role = next(role for role in rm2.ROLES if role.key == modem.role)
        profile = RM2_PROFILE
        values = rm2.role_values(role, assignment)
        title = f"Модем «{modem.title}» — {role.title}"
        params = [
            LabTaskParam(name="Профиль", value=f"{profile}, {role.mode}"),
            LabTaskParam(
                name="RX", value=f"{fmt_khz(values.rx_khz)}, {values.rx_symbol_rate_ksps} кСимв/с"
            ),
            LabTaskParam(name="IP address модема", value=f"{values.ip_address} /{rm2.PREFIX}"),
            *(
                LabTaskParam(name="TX map", value=f"{network} /{rm2.PREFIX} → SVLAN {svlan}")
                for network, svlan in values.tx_maps
            ),
            LabTaskParam(name="SVLAN RX", value=str(values.svlan_rx)),
        ]
        steps += [_rm2_site_step(role), _basic_step(profile, role.mode), _rm2_rx_step(values)]
        if role is rm2.HUB:
            params.append(
                LabTaskParam(name="Прямой канал (TX)", value=fmt_khz(assignment.hub.tx_khz))
            )
            steps.append(_rm2_forward_steps(assignment.hub.tx_khz)[0])
        if received := next((link for link in rm2.RETURN_LINKS if link.receiver is role), None):
            tx = rm2.link_tx_khz(received, assignment)
            params.append(
                LabTaskParam(name="Return channel 1", value=f"{fmt_khz(tx)}, TX mode выключен")
            )
            steps.append(
                _step(
                    "Return channel 1 — параметры обратного канала без передачи",
                    f"Station number: {received.station_number}. Frequency (kHz): {tx}. "
                    f"SymRate (kSps): {rm2.RETURN_SYMBOL_RATE_KSPS}. TX mode оставьте выключенным.",
                    APPLY,
                )
            )
        steps.append(_rm2_routing_step(values))
    elif topology == rm3.TOPOLOGY and isinstance(assignment, rm3.Rm3Assignment):
        role = next(role for role in rm3.ROLES if role.key == modem.role)
        profile = RM3_PROFILE
        plan = rm3.assigned_plan(assignment)
        values = rm3.role_values(role, plan)
        title = f"Модем «{modem.title}» — {role.title}"
        params = [
            param
            for param in _rm3_params(role, values, plan)
            if not param.name.startswith("C/N") and param.name != "TX level"
        ]
        params.append(
            LabTaskParam(name="TX level", value=f"−{values.tx_level_db} dBm, TX выключен")
        )
        steps += [
            _rm3_site_step(plan),
            _basic_step(profile, role.mode),
            _rm3_rx_step(plan, ""),
            _step("Modulator — задайте TX level по таблице и оставьте TX on выключенным."),
            _step("TLC — задайте TLC enable и Max TLC TX level по таблице."),
        ]
        if role is rm3.HUB:
            steps += [
                _rm3_hub_tx_step(plan),
                *_rm3_tdma_steps(plan, solo=True),
                _step(
                    "Network → Stations — размер таблицы",
                    f"В Table parameters задайте Size (stations) = {rm3.STATION_TABLE_SIZE}. "
                    "Серийные номера других модемов не вводите.",
                ),
            ]
        steps.append(_rm3_routing_step(values, modem))
    else:
        raise ValueError(f"Нет одиночного задания для {topology}")

    steps.extend(
        [
            _step(
                f"Примените профиль {profile}, не включая TX",
                "Не проверяйте связь с другим модемом.",
            ),
            RM3_SAVE_STEP if topology == rm3.TOPOLOGY else SAVE_STEP,
        ]
    )
    return LabTaskOut(
        goal=(
            f"Одиночная настройка без вхождения в связь, план № {frequency_plan or 1}. "
            "Работайте только со своим модемом. TX оставьте выключенным; связь проверять не нужно."
        ),
        sections=[LabTaskSection(title=title, params=params, steps=steps)],
    )


def build_task(
    topology: str | None,
    position: int,
    modems: Sequence[TaskModem],
    link: Link,
    frequency_plan: int | None = None,
    assignment: r448tn.PairAssignment | rm2.Rm2Assignment | rm3.Rm3Assignment | None = None,
    plan_edited: bool = False,
) -> LabTaskOut | None:
    """Задание для студента: разделы только по его модемам. `modems` — модемы пары по порядку.
    Без `assignment` — частотный план № 1; `plan_edited` — значения плана поправлены руками."""
    if topology not in ("scpc", "dama", "r448tn", rm2.TOPOLOGY, rm3.TOPOLOGY):
        return None
    if len(modems) != modems_in_group(topology):
        return None
    if topology == rm3.TOPOLOGY:
        assert assignment is None or isinstance(assignment, rm3.Rm3Assignment)
        assigned = assignment or rm3.default_assignment()
        return _rm3_task(position, modems, rm3.assigned_plan(assigned))
    if topology == rm2.TOPOLOGY:
        assert assignment is None or isinstance(assignment, rm2.Rm2Assignment)
        return _rm2_task(position, modems, assignment or rm2.default_assignment())
    if topology == "r448tn":
        numbers = station_numbers(modems)
        by_number = dict(zip(numbers, modems, strict=True))
        assert assignment is None or isinstance(assignment, r448tn.PairAssignment)
        assigned = assignment or r448tn.default_assignment()
        # Значения, исправленные преподавателем, уже не план № N — номер только запутает.
        title = f"Пара {position}" + (
            "" if plan_edited else f", частотный план № {frequency_plan or 1}"
        )
        return LabTaskOut(
            goal=(
                f"{title}: связь «точка-точка» в С-диапазоне без КА — станции № 1 "
                f"«{by_number[1].title}» и № 2 «{by_number[2].title}» соединены кабелем через "
                "сумматор. Настройте модем своей станции: Site setup, профиль SCPC modem, IP "
                "routing, затем подберите уровень передачи по C/N у корреспондента. Делайте "
                "шаги по порядку, после каждого — Apply."
            ),
            sections=[
                _r448tn_section(modem, number, assigned)
                for number, modem in sorted(by_number.items())
                if modem.is_yours
            ],
        )
    plan = pair_plan(position, link)
    sections: list[LabTaskSection] = []
    if topology == "dama":
        hub = next((m for m in modems if m.role == "hub"), modems[0])
        station = next((m for m in modems if m is not hub), None)
        if hub.is_yours:
            sections.append(_hub_section(hub, station, plan, link))
        if station is not None and station.is_yours:
            sections.append(_station_section(station, plan, link))
        goal = (
            f"Пара {position}: поднять связь DAMA между центром «{hub.title}» и станцией "
            f"«{station.title if station else '—'}» — прямой канал от центра к станции и "
            "обратный от станции к центру, затем маршрутизацию SVLAN. Центр настраивается "
            "первым: станция заработает, только когда центр запущен и записал её в Return "
            "channel 1. Делайте шаги по порядку, после каждого — Apply."
        )
    else:
        for index, modem in enumerate(modems):
            if modem.is_yours:
                sections.append(_scpc_section(modem, index == 0, plan, link))
        goal = (
            f"Пара {position}: поднять связь SCPC «точка-точка» между модемами "
            f"«{modems[0].title}» и «{modems[1].title}» в обе стороны, затем маршрутизацию "
            "SVLAN. Делайте шаги по порядку, после каждого — Apply."
        )
    return LabTaskOut(goal=goal, sections=sections)
