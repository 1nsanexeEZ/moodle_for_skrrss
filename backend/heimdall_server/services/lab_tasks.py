"""Задание студенту в лабораторной с модемами: что и с какими значениями настроить на своём модеме.

Частоты выдаются по номеру пары, чтобы пары на общей шине ПЧ не мешали друг другу: пара N на
50 МГц выше пары N − 1 (план из docs/laboratories.md). Значения рассчитаны на связь по ПЧ
(LO = 0): частота в профиле — это частота в кабеле. Через спутник частоты зависят от LO и
транспондера, их называет преподаватель.

Правила, по которым сервер засчитывает настройку, — services/scpc_progress и dama_progress:
задание с ними согласовано (зазор между частотами пары больше Carrier search bw + полосы).
"""

from collections.abc import Sequence
from dataclasses import dataclass

from heimdall_server.schemas.labs import LabTaskOut, LabTaskParam, LabTaskSection
from heimdall_server.services.dama_progress import PROFILE_NUMBER as DAMA_PROFILE
from heimdall_server.services.modem_checks import Link, fmt_khz

PAIR_STEP_KHZ = 50_000
# Пара 1 — частоты из примера пособия (рис. 2.6–2.10).
FIRST_HIGH_KHZ = 1_410_000
FIRST_LOW_KHZ = 1_400_000
SYMBOL_RATE_KSPS = 1000


@dataclass(frozen=True)
class TaskModem:
    title: str
    role: str | None  # DAMA: hub или station
    is_yours: bool
    serial_number: str | None  # SN из справочника, у станции нужен для Return channel


@dataclass(frozen=True)
class PairPlan:
    """Частоты и SVLAN пары: «вперёд» — от первого модема (A, центр) ко второму (B, станция)."""

    forward_khz: int | None  # None — через спутник, частоты называет преподаватель
    back_khz: int | None
    svlan_forward: int
    svlan_back: int


def pair_plan(position: int, link: Link) -> PairPlan:
    offset = (position - 1) * PAIR_STEP_KHZ
    satellite = link.medium == "satellite"
    return PairPlan(
        forward_khz=None if satellite else FIRST_HIGH_KHZ + offset,
        back_khz=None if satellite else FIRST_LOW_KHZ + offset,
        svlan_forward=position * 10 + 1,
        svlan_back=position * 10 + 2,
    )


def _khz(value: int | None) -> str:
    return fmt_khz(value) if value is not None else "назовёт преподаватель"


def _site_step(link: Link) -> str:
    if link.medium == "satellite":
        return "Site setup: LO, питание LNB/BUC и SpInv — по тракту, который назовёт преподаватель"
    return "Site setup: LO приёма и передачи = 0, SpInv выключен — модемы соединены по ПЧ"


def _routing_steps(out_svlan: int, in_svlan: int) -> list[str]:
    return [
        f"Routing → Add TX map: сеть ПК напарника (как в пособии), SVLAN {out_svlan}",
        f"Routing → Add SVLAN RX: SVLAN {in_svlan}",
    ]


SAVE_STEP = "Когда связь поднимется, сохраните настройки: Save config"


def _scpc_section(modem: TaskModem, first: bool, plan: PairPlan, link: Link) -> LabTaskSection:
    tx, rx = (plan.forward_khz, plan.back_khz) if first else (plan.back_khz, plan.forward_khz)
    out_svlan, in_svlan = (
        (plan.svlan_forward, plan.svlan_back) if first else (plan.svlan_back, plan.svlan_forward)
    )
    return LabTaskSection(
        title=f"Модем «{modem.title}» — SCPC modem",
        params=[
            LabTaskParam(name="Частота передачи (TX)", value=_khz(tx)),
            LabTaskParam(name="Частота приёма (RX)", value=_khz(rx)),
            LabTaskParam(name="SymRate TX и RX", value=f"{SYMBOL_RATE_KSPS} кСимв/с"),
            LabTaskParam(
                name="SVLAN к напарнику / от напарника", value=f"{out_svlan} / {in_svlan}"
            ),
        ],
        steps=[
            _site_step(link),
            "Profiles → свободный профиль → Basic: режим SCPC modem, Valid и Autorun",
            f"TDM/SCPC RX: Demodulator 1 включён, частота {_khz(rx)}, SymRate {SYMBOL_RATE_KSPS}",
            f"TDM/SCPC TX: частота {_khz(tx)}, SymRate {SYMBOL_RATE_KSPS}",
            "Modulator: TX on",
            *_routing_steps(out_svlan, in_svlan),
            "Запустите профиль (Run) и дождитесь, пока демодулятор захватит несущую напарника",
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
            _site_step(link),
            f"Profiles → профиль {DAMA_PROFILE} → Basic: режим DAMA hub, Valid и Autorun",
            f"TDM/SCPC RX (приём станции): частота {_khz(plan.back_khz)}, "
            f"SymRate {SYMBOL_RATE_KSPS}",
            f"TDM TX (прямой канал): частота {_khz(plan.forward_khz)}, SymRate {SYMBOL_RATE_KSPS}",
            "Modulator: TX on",
            f"Return channel 1: Station number 1, Serial number {serial}, частота "
            f"{_khz(plan.back_khz)}, SymRate {SYMBOL_RATE_KSPS}, TX mode = ON",
            *_routing_steps(plan.svlan_forward, plan.svlan_back),
            "Запустите профиль (Run): станция примет прямой канал и начнёт передавать",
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
            _site_step(link),
            f"Profiles → профиль {DAMA_PROFILE} → Basic: режим DAMA station, Valid и Autorun",
            f"TDM/SCPC RX: частота {_khz(plan.forward_khz)}, SymRate {SYMBOL_RATE_KSPS}",
            "Вкладки передачи у станции нет: частоту и разрешение передавать ей даёт центр. "
            "Скажите напарнику SN своего модема — он впишет его в Return channel",
            *_routing_steps(plan.svlan_back, plan.svlan_forward),
            "Запустите профиль (Run): станция примет центр и, получив разрешение, начнёт передачу",
            SAVE_STEP,
        ],
    )


def build_task(
    topology: str | None, position: int, modems: Sequence[TaskModem], link: Link
) -> LabTaskOut | None:
    """Задание для студента: разделы только по его модемам. `modems` — модемы пары по порядку."""
    if topology not in ("scpc", "dama") or len(modems) != 2:
        return None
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
            "обратный от станции к центру, затем маршрутизацию SVLAN."
        )
    else:
        for index, modem in enumerate(modems):
            if modem.is_yours:
                sections.append(_scpc_section(modem, index == 0, plan, link))
        goal = (
            f"Пара {position}: поднять связь SCPC «точка-точка» между модемами "
            f"«{modems[0].title}» и «{modems[1].title}» в обе стороны, затем маршрутизацию SVLAN."
        )
    return LabTaskOut(goal=goal, sections=sections)
