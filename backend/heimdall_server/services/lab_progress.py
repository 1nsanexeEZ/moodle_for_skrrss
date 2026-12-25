"""Пересчёт процента выполнения пар в идущих лабораторных с модемами.

Вызывается после каждого круга опроса модемов и при запуске лабораторной. Снимки модемов
берутся из справочника (их уже прочитал services/modem_poller), правила этапов — из
services/scpc_progress, dama_progress, r448tn_progress, rm2_progress и rm3_progress. У пары
хранится текущий процент, лучший за запуск, время первого 100 % и время, когда каждый этап
впервые оказался выполнен целиком.

На общей среде (шина ПЧ, спутник) модемы слышат друг друга, поэтому в расчёт идут несущие всех
модемов справочника, а не только модемов пары.
"""

from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import get_args

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from heimdall_server.config import Settings
from heimdall_server.models import LabLaunch, LabModem, LabPair, LabPairModem, LabParticipant
from heimdall_server.models.test import DEFAULT_THRESHOLDS
from heimdall_server.services.dama_progress import evaluate_dama
from heimdall_server.services.grading import grade_to_value
from heimdall_server.services.lab_catalog import LABS_BY_KEY, modems_in_group
from heimdall_server.services.modem_checks import MemberTodo, member_percent, member_todo
from heimdall_server.services.modem_poller import is_failing, modem_state, stale_after
from heimdall_server.services.r448tn_progress import (
    PairAssignment,
    evaluate_r448tn,
    pair_assignment,
)
from heimdall_server.services.rm2_progress import TOPOLOGY as RM2_TOPOLOGY
from heimdall_server.services.rm2_progress import (
    evaluate_rm2,
    group_assignment,
)
from heimdall_server.services.rm2_progress import roles_of as rm2_roles_of
from heimdall_server.services.rm3_progress import TOPOLOGY as RM3_TOPOLOGY
from heimdall_server.services.rm3_progress import assigned_plan, evaluate_rm3
from heimdall_server.services.rm3_progress import group_assignment as rm3_group_assignment
from heimdall_server.services.rm3_progress import roles_of as rm3_roles_of
from heimdall_server.services.scpc_progress import (
    Carrier,
    Link,
    LinkMedium,
    ModemView,
    PairProgress,
    carrier_of,
    evaluate_pair,
)
from heimdall_server.services.solo_progress import evaluate_solo
from heimdall_server.uhp.models import UhpConfig, UhpStatus

MODEM_LAB_KEYS = sorted(key for key, lab in LABS_BY_KEY.items() if lab.setup == "modems")


def current_sequence(modem: LabModem | None) -> int | None:
    """Номер последнего Save config (банк 0) по последнему снимку настроек."""
    if modem is None or not modem.config:
        return None
    banks = UhpConfig.model_validate(modem.config).config_banks
    return next((bank.sequence for bank in banks if bank.bank == 0), None)


def launch_link(launch: LabLaunch) -> Link:
    """Как соединены модемы в запуске. Ранние запуски хранили только сдвиг: 0 — кабель."""
    settings = launch.settings or {}
    translation = int(settings.get("translation_khz", 0))
    medium = settings.get("medium")
    if medium not in get_args(LinkMedium):
        medium = "satellite" if translation else "cable"
    return Link(medium=medium, translation_khz=translation)


def launch_solo(launch: LabLaunch) -> bool:
    return (launch.settings or {}).get("solo") is True


def view_of(
    modem: LabModem,
    title: str,
    settings: Settings,
    now: datetime,
    baseline_sequence: int | None = None,
) -> ModemView:
    return ModemView(
        title=title,
        online=modem_state(modem, settings, now) == "online",
        status=UhpStatus.model_validate(modem.status) if modem.status else None,
        config=UhpConfig.model_validate(modem.config) if modem.config else None,
        baseline_sequence=baseline_sequence,
        modem_id=modem.id,
    )


def _slot_view(slot: LabPairModem, settings: Settings, now: datetime) -> ModemView:
    modem = slot.modem
    if modem is None:
        return ModemView(title=slot.modem_title, online=False, status=None, config=None)
    if slot.baseline_sequence is None:
        # Модем не отвечал при старте: базовой линией станет первый полученный снимок.
        slot.baseline_sequence = current_sequence(modem)
    return view_of(modem, slot.modem_title, settings, now, slot.baseline_sequence)


def _solo_view(slot: LabPairModem, settings: Settings, now: datetime) -> ModemView:
    view = _slot_view(slot, settings, now)
    modem = slot.modem
    if modem is None:
        return view
    config_max_age = timedelta(seconds=settings.uhp_config_interval_s) + stale_after(settings)
    if modem.config_at is None or now - modem.config_at > config_max_age or modem.config_error:
        view = replace(view, config=None)
    if is_failing(modem):
        view = replace(view, online=False)
    return view


def air_carriers(
    modems: Iterable[LabModem],
    pairs: Iterable[LabPair],
    link: Link,
    settings: Settings,
    now: datetime,
) -> list[Carrier]:
    """Несущие всех модемов справочника, которые сейчас передают, с номером пары запуска."""
    positions = {
        # У только что созданной пары modem_id ещё не заполнен: он появится после flush.
        (slot.modem.id if slot.modem is not None else slot.modem_id): pair.position
        for pair in pairs
        for slot in pair.modems
    }
    carriers = []
    for modem in modems:
        view = view_of(modem, modem.title, settings, now)
        if (carrier := carrier_of(view, link, positions.get(modem.id))) is not None:
            carriers.append(carrier)
    return carriers


def _keep_milestones(progress: PairProgress, previous: dict | None, now: datetime) -> None:
    reached = {}
    if previous:
        for stage in previous.get("stages", []):
            if stage.get("reached_at"):
                reached[stage["key"]] = datetime.fromisoformat(stage["reached_at"])
    for stage in progress.stages:
        # Время первого выполнения не сбрасывается, даже если студент потом что-то сломал.
        stage.reached_at = reached.get(stage.key) or (now if stage.done else None)


# Р-448ТН: владельцы проверок станции № 1 — a, станции № 2 — b (services/r448tn_progress).
R448TN_SIDES = {"station1": "a", "station2": "b"}


def members_todo(pair: LabPair, topology: str | None) -> dict[int, list[MemberTodo]]:
    """Непройденные проверки каждого студента пары: по ролям его модемов, как его процент."""
    slots = sorted(pair.modems, key=lambda slot: slot.position)
    if not pair.progress or not slots:
        return {}
    try:
        progress = PairProgress.model_validate(pair.progress)
        if len(slots) == 1:
            own = {
                owner for stage in progress.stages for item in stage.items for owner in item.owners
            }
            return {member.student_id: member_todo(progress, own) for member in pair.members}
        roles = slot_roles(slots, topology)
    except ValueError:  # роли группы не сходятся с составом — процента по студентам тоже нет
        return {}
    return {
        member.student_id: member_todo(
            progress,
            {roles[s.position] for s in slots if s.student_id in (member.student_id, None)},
        )
        for member in pair.members
    }


def slot_roles(slots: Sequence[LabPairModem], topology: str | None) -> dict[int, str]:
    """Роль модема пары по позиции: a/b у SCPC и Р-448ТН, hub/station у DAMA, роли группы у РМ № 2
    и РМ № 3 (как владельцы проверок)."""
    if topology in (RM2_TOPOLOGY, RM3_TOPOLOGY):
        roles_of = rm2_roles_of if topology == RM2_TOPOLOGY else rm3_roles_of
        roles = roles_of([slot.role for slot in slots])
        return {slot.position: role.key for slot, role in zip(slots, roles, strict=True)}
    if topology == "dama":
        # Центр — модем с ролью hub; если роли нет (старый запуск) — первый в паре.
        hub = next((slot for slot in slots if slot.role == "hub"), slots[0])
        return {slot.position: "hub" if slot is hub else "station" for slot in slots}
    if topology == "r448tn":
        # Станция № 1 — модем с ролью station1; если ролей нет — по порядку в паре.
        sides = {slot.position: R448TN_SIDES.get(slot.role or "") for slot in slots}
        if sorted(str(side) for side in sides.values()) == ["a", "b"]:
            return {position: str(side) for position, side in sides.items()}
    return {slot.position: "a" if index == 0 else "b" for index, slot in enumerate(slots)}


def _r448tn_progress(
    slots: Sequence[LabPairModem],
    roles: dict[int, str],
    settings: Settings,
    now: datetime,
    assignment: PairAssignment,
) -> tuple[PairProgress, dict[int, str]]:
    """Частоты станций заданы заданием, среда — кабель через сумматор: эфир не нужен.

    Номер станции определяет то, что студенты настроили, а не только выбор преподавателя: если
    модемы настроены «наоборот» и с переставленными ролями пара выполнена строго лучше, роли
    меняются местами и сохраняются — вместе с ними меняются задание студента и бейджи монитора.
    """
    first = next(slot for slot in slots if roles[slot.position] == "a")
    second = next(slot for slot in slots if slot is not first)
    one, two = _slot_view(first, settings, now), _slot_view(second, settings, now)
    progress = evaluate_r448tn(one, two, assignment)
    swapped = evaluate_r448tn(two, one, assignment)
    if swapped.percent <= progress.percent:
        return progress, roles
    first.role, second.role = "station2", "station1"
    return swapped, {first.position: "b", second.position: "a"}


def update_pair(
    pair: LabPair,
    link: Link,
    carriers: Sequence[Carrier],
    settings: Settings,
    now: datetime,
    topology: str | None = "scpc",
    *,
    solo: bool = False,
) -> None:
    slots = sorted(pair.modems, key=lambda slot: slot.position)
    if len(slots) != (1 if solo else modems_in_group(topology)):
        return
    roles = {} if solo else slot_roles(slots, topology)
    if solo:
        slot = slots[0]
        assert topology is not None and slot.role is not None
        progress = evaluate_solo(
            topology, slot.role, _solo_view(slot, settings, now), pair.assignment
        )
    elif topology == RM2_TOPOLOGY:
        progress = evaluate_rm2(
            {roles[slot.position]: _slot_view(slot, settings, now) for slot in slots},
            group_assignment(pair.assignment),
        )
    elif topology == RM3_TOPOLOGY:
        progress = evaluate_rm3(
            {roles[slot.position]: _slot_view(slot, settings, now) for slot in slots},
            assigned_plan(rm3_group_assignment(pair.assignment)),
        )
    elif topology == "dama":
        hub = next(slot for slot in slots if roles[slot.position] == "hub")
        station = next(slot for slot in slots if slot is not hub)
        progress = evaluate_dama(
            _slot_view(hub, settings, now), _slot_view(station, settings, now), link, carriers
        )
    elif topology == "r448tn":
        assignment = pair_assignment(pair.assignment)
        progress, roles = _r448tn_progress(slots, roles, settings, now, assignment)
    else:
        progress = evaluate_pair(
            _slot_view(slots[0], settings, now),
            _slot_view(slots[1], settings, now),
            link,
            carriers,
        )
    _keep_milestones(progress, pair.progress, now)
    pair.progress = progress.model_dump(mode="json")
    pair.progress_percent = progress.percent
    pair.best_percent = max(pair.best_percent or 0, progress.percent)
    pair.stage = progress.stage
    pair.last_report_at = now
    for member in pair.members:
        if solo:
            member.progress_percent = progress.percent
            member.best_percent = max(member.best_percent or 0, progress.percent)
            continue
        # Модем без студента ведёт напарник: в паре студент один, модем — его; в группе РМ № 2
        # такой модем идёт в зачёт каждому её студенту.
        own = {roles[s.position] for s in slots if s.student_id in (member.student_id, None)}
        member.progress_percent = member_percent(progress, own)
        member.best_percent = max(member.best_percent or 0, member.progress_percent)
    if progress.percent == 100 and pair.completed_at is None:
        pair.completed_at = now


def evaluate_pairs(
    pairs: Sequence[LabPair],
    link: Link,
    modems: Sequence[LabModem],
    settings: Settings,
    now: datetime,
    topology: str | None = "scpc",
    *,
    solo: bool = False,
) -> None:
    """Пересчитать пары запуска. `modems` — весь справочник: на шине мешают и чужие модемы."""
    carriers = [] if solo else air_carriers(modems, pairs, link, settings, now)
    for pair in pairs:
        update_pair(pair, link, carriers, settings, now, topology, solo=solo)


def suggested_grade(best_percent: int | None) -> int:
    """Оценка 2–5 по лучшему проценту за запуск, пороги — как у тестов по умолчанию.

    С весами этапов это значит: связь поднята, но без SVLAN — 4; всё, кроме сохранения, — 5.
    Для пары — по проценту пары, для студента — по его собственному.
    """
    return grade_to_value(best_percent or 0, 100, DEFAULT_THRESHOLDS)


def grade_comment(pair: LabPair, started_at: datetime, member: LabParticipant | None) -> str:
    comment = f"Пара {pair.position}: выполнено {pair.best_percent or 0} %"
    if member is not None:
        comment += f", лично — {member.best_percent or 0} %"
    if pair.completed_at is not None:
        minutes = max(0, round((pair.completed_at - started_at).total_seconds() / 60))
        comment += f", полностью — за {minutes} мин"
    return comment


async def refresh_active_launches(db: AsyncSession, settings: Settings) -> None:
    launches = list(
        await db.scalars(
            select(LabLaunch)
            .options(
                selectinload(LabLaunch.pairs)
                .selectinload(LabPair.modems)
                .selectinload(LabPairModem.modem),
                selectinload(LabLaunch.pairs).selectinload(LabPair.members),
            )
            .where(LabLaunch.status == "active", LabLaunch.lab_key.in_(MODEM_LAB_KEYS))
        )
    )
    if not launches:
        return
    modems = list(await db.scalars(select(LabModem)))
    now = datetime.now(UTC)
    for launch in launches:
        lab = LABS_BY_KEY[launch.lab_key]
        evaluate_pairs(
            launch.pairs,
            launch_link(launch),
            modems,
            settings,
            now,
            lab.topology,
            solo=launch_solo(launch),
        )
    await db.commit()
