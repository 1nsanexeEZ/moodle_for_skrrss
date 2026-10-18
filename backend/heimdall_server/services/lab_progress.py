"""Пересчёт процента выполнения пар в идущих лабораторных с модемами.

Вызывается после каждого круга опроса модемов и при запуске лабораторной. Снимки модемов
берутся из справочника (их уже прочитал services/modem_poller), правила этапов — из
services/scpc_progress. У пары хранится текущий процент, лучший за запуск, время первого 100 %
и время, когда каждый этап впервые оказался выполнен целиком.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from heimdall_server.config import Settings
from heimdall_server.models import LabLaunch, LabModem, LabPair, LabPairModem
from heimdall_server.models.test import DEFAULT_THRESHOLDS
from heimdall_server.services.grading import grade_to_value
from heimdall_server.services.lab_catalog import LABS_BY_KEY
from heimdall_server.services.modem_poller import modem_state
from heimdall_server.services.scpc_progress import ModemView, PairProgress, evaluate_pair
from heimdall_server.uhp.models import UhpConfig, UhpStatus

MODEM_LAB_KEYS = sorted(key for key, lab in LABS_BY_KEY.items() if lab.setup == "modems")


def current_sequence(modem: LabModem | None) -> int | None:
    """Номер последнего Save config (банк 0) по последнему снимку настроек."""
    if modem is None or not modem.config:
        return None
    banks = UhpConfig.model_validate(modem.config).config_banks
    return next((bank.sequence for bank in banks if bank.bank == 0), None)


def _view(slot: LabPairModem, settings: Settings, now: datetime) -> ModemView:
    modem = slot.modem
    if modem is None:
        return ModemView(title=slot.modem_title, online=False, status=None, config=None)
    if slot.baseline_sequence is None:
        # Модем не отвечал при старте: базовой линией станет первый полученный снимок.
        slot.baseline_sequence = current_sequence(modem)
    return ModemView(
        title=slot.modem_title,
        online=modem_state(modem, settings, now) == "online",
        status=UhpStatus.model_validate(modem.status) if modem.status else None,
        config=UhpConfig.model_validate(modem.config) if modem.config else None,
        baseline_sequence=slot.baseline_sequence,
    )


def _keep_milestones(progress: PairProgress, previous: dict | None, now: datetime) -> None:
    reached = {}
    if previous:
        for stage in previous.get("stages", []):
            if stage.get("reached_at"):
                reached[stage["key"]] = datetime.fromisoformat(stage["reached_at"])
    for stage in progress.stages:
        # Время первого выполнения не сбрасывается, даже если студент потом что-то сломал.
        stage.reached_at = reached.get(stage.key) or (now if stage.done else None)


def update_pair(pair: LabPair, translation_khz: int, settings: Settings, now: datetime) -> None:
    slots = sorted(pair.modems, key=lambda slot: slot.position)
    if len(slots) != 2:
        return
    progress = evaluate_pair(
        _view(slots[0], settings, now), _view(slots[1], settings, now), translation_khz
    )
    _keep_milestones(progress, pair.progress, now)
    pair.progress = progress.model_dump(mode="json")
    pair.progress_percent = progress.percent
    pair.best_percent = max(pair.best_percent or 0, progress.percent)
    pair.stage = progress.stage
    pair.last_report_at = now
    if progress.percent == 100 and pair.completed_at is None:
        pair.completed_at = now


def suggested_grade(pair: LabPair) -> int:
    """Оценка 2–5 по лучшему проценту за запуск, пороги — как у тестов по умолчанию.

    С весами этапов это значит: связь поднята, но без SVLAN — 4; всё, кроме сохранения, — 5.
    """
    return grade_to_value(pair.best_percent or 0, 100, DEFAULT_THRESHOLDS)


def grade_comment(pair: LabPair, started_at: datetime) -> str:
    comment = f"Пара {pair.position}: выполнено {pair.best_percent or 0} %"
    if pair.completed_at is not None:
        minutes = max(0, round((pair.completed_at - started_at).total_seconds() / 60))
        comment += f", полностью — за {minutes} мин"
    return comment


def launch_translation(launch: LabLaunch) -> int:
    return int((launch.settings or {}).get("translation_khz", 0))


async def refresh_active_launches(db: AsyncSession, settings: Settings) -> None:
    launches = await db.scalars(
        select(LabLaunch)
        .options(
            selectinload(LabLaunch.pairs)
            .selectinload(LabPair.modems)
            .selectinload(LabPairModem.modem)
        )
        .where(LabLaunch.status == "active", LabLaunch.lab_key.in_(MODEM_LAB_KEYS))
    )
    now = datetime.now(UTC)
    for launch in launches:
        for pair in launch.pairs:
            update_pair(pair, launch_translation(launch), settings, now)
    await db.commit()
