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

У Р-448ТН (С-диапазон, без КА) частоты и адреса станций № 1 и № 2 берутся из задания пары: пул по
частотному плану, значения правит преподаватель (services/r448tn_progress.PairAssignment), названия
полей — как на UHP-20X 3.5 (tests/fixtures/r448tn_c_station*).

У РМ № 2 значения сняты с настроенного рабочего места (services/rm2_progress, задание по роли модема
в группе). Названия полей — как на UHP-20X 3.5 (tests/fixtures/rm2_*).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from heimdall_server.schemas.labs import LabTaskOut, LabTaskParam, LabTaskSection
from heimdall_server.services import r448tn_progress as r448tn
from heimdall_server.services import rm2_progress as rm2
from heimdall_server.services.dama_progress import PROFILE_NUMBER as DAMA_PROFILE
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
                name="ПК курсанта",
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
                f"Адрес {station.server_address} (10.0.0.x) не удаляйте: по нему сервер "
                "опрашивает модем.",
            ),
            _step(
                "Адрес ПК курсанта",
                f"В настройках сетевой карты ПК: IP {station.pc_address}, маска 255.255.255.0, "
                f"шлюз {station.ip_address}.",
                f"Проверка связи: ping {other.pc_address} (ПК корреспондента).",
            ),
        ],
    )


RM2_PROFILE = 1
RM2_CN_RANGE = f"{rm2.CN_MIN_DB:.0f}–{rm2.CN_MAX_DB:.0f} дБ"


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
        f"Адрес из {rm2.MANAGEMENT_SUBNET} не удаляйте: это управляющий адрес модема.",
    )


def _rm2_section(
    modem: TaskModem,
    role: rm2.Rm2Role,
    by_role: Mapping[str, TaskModem],
    assignment: rm2.Rm2Assignment,
) -> LabTaskSection:
    values = rm2.role_values(role, assignment)
    # Обратный канал, который этот модем принимает (центр, inroute) или передаёт (станции).
    received = next((link for link in rm2.RETURN_LINKS if link.receiver is role), None)
    sent = next((link for link in rm2.RETURN_LINKS if link.station is role), None)
    params = [
        LabTaskParam(name="Профиль", value=f"{RM2_PROFILE}, {role.mode}"),
        LabTaskParam(
            name="Управляющий адрес",
            value=f"из {rm2.MANAGEMENT_SUBNET}, стоит по умолчанию — не удаляйте",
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
    return LabTaskSection(
        title=f"Модем «{modem.title}» — {role.title}, {role.mode}", params=params, steps=steps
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


def build_task(
    topology: str | None,
    position: int,
    modems: Sequence[TaskModem],
    link: Link,
    frequency_plan: int | None = None,
    assignment: r448tn.PairAssignment | rm2.Rm2Assignment | None = None,
) -> LabTaskOut | None:
    """Задание для студента: разделы только по его модемам. `modems` — модемы пары по порядку."""
    if topology not in ("scpc", "dama", "r448tn", rm2.TOPOLOGY):
        return None
    if len(modems) != rm2.modems_in_group(topology):
        return None
    if topology == rm2.TOPOLOGY:
        assert assignment is None or isinstance(assignment, rm2.Rm2Assignment)
        return _rm2_task(position, modems, assignment or rm2.pool_assignment(frequency_plan or 1))
    if topology == "r448tn":
        numbers = station_numbers(modems)
        by_number = dict(zip(numbers, modems, strict=True))
        assert assignment is None or isinstance(assignment, r448tn.PairAssignment)
        plan_number = frequency_plan or 1
        pool = r448tn.pool_assignment(plan_number)
        assigned = assignment or pool
        # Значения, исправленные преподавателем, уже не план № N — номер только запутает.
        title = f"Пара {position}" + (
            f", частотный план № {plan_number}" if assigned == pool else ""
        )
        return LabTaskOut(
            goal=(
                f"{title}: настроить Р-448ТН в С-диапазоне без КА — станции № 1 "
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
