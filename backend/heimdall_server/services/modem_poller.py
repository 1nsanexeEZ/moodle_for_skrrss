"""Фоновый опрос модемов из справочника.

Состояние (Overview, демодулятор, модулятор) читается каждые `uhp_status_interval_s`,
настройки — не чаще `uhp_config_interval_s`, недоступный модем — раз в `uhp_offline_interval_s`.
Модемы опрашиваются параллельно, но к одному модему одновременно идёт только один опрос:
его веб-серверу тяжело даже от браузера.
"""

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from heimdall_server.config import Settings
from heimdall_server.models import LabModem
from heimdall_server.schemas.modems import ModemState
from heimdall_server.uhp.client import (
    HTTP_OPTIONS,
    UhpClient,
    UhpPageError,
    UhpUnavailableError,
)
from heimdall_server.uhp.models import UhpSnapshot

log = logging.getLogger(__name__)

MAX_PARALLEL_MODEMS = 8


def modem_base_url(address: str) -> str:
    return f"http://{address}"


def stale_after(settings: Settings) -> timedelta:
    # Три пропущенных опроса подряд — данные уже не «сейчас».
    return timedelta(seconds=max(20.0, settings.uhp_status_interval_s * 3))


def modem_state(modem: LabModem, settings: Settings, now: datetime) -> ModemState:
    if is_down(modem, settings, now):
        return "wrong_device" if modem.wrong_device else "offline"
    if modem.status_at is not None and now - modem.status_at <= stale_after(settings):
        return "online"
    return "unknown"


def is_failing(modem: LabModem) -> bool:
    """Последний опрос закончился ошибкой."""
    return modem.last_error_at is not None and (
        modem.status_at is None or modem.last_error_at >= modem.status_at
    )


def is_down(modem: LabModem, settings: Settings, now: datetime) -> bool:
    """Модем недоступен: опрос заканчивается ошибкой, а свежих данных уже нет.

    Один сорвавшийся опрос — ещё не «нет связи»: старые модемы иногда не принимают соединение
    вовремя. Пока последние данные свежие, модем считается на связи. Чужой модем — сразу.
    """
    if not is_failing(modem):
        return False
    if modem.wrong_device:
        return True
    return modem.status_at is None or now - modem.status_at > stale_after(settings)


class ModemPoller:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], settings: Settings) -> None:
        self._sessionmaker = sessionmaker
        self._settings = settings
        # Для тестов: сюда подставляется транспорт, ведущий на эмулятор.
        self.transport: httpx.AsyncBaseTransport | None = None
        self._locks: dict[int, asyncio.Lock] = {}
        self._task: asyncio.Task[None] | None = None

    # --- жизненный цикл ---
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="modem-poller")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _run(self) -> None:
        while True:
            try:
                await self.poll_due()
            except Exception:  # опрос не должен останавливаться из-за одной ошибки
                log.exception("Ошибка опроса модемов")
            await asyncio.sleep(self._settings.uhp_status_interval_s)

    # --- опрос ---
    def _due(self, modem: LabModem, now: datetime) -> tuple[bool, bool]:
        """(опрашивать ли сейчас, читать ли настройки)."""
        settings = self._settings
        if is_down(modem, settings, now):
            # Недоступный модем опрашиваем реже; после одного сбоя — в обычном темпе.
            last = modem.last_error_at
            due = last is None or now - last >= timedelta(seconds=settings.uhp_offline_interval_s)
            return due, True
        config_due = modem.config_at is None or now - modem.config_at >= timedelta(
            seconds=settings.uhp_config_interval_s
        )
        return True, config_due

    async def poll_due(self) -> None:
        now = datetime.now(UTC)
        async with self._sessionmaker() as db:
            modems = list(await db.scalars(select(LabModem).order_by(LabModem.id)))
        jobs = []
        for modem in modems:
            due, with_config = self._due(modem, now)
            if due and not self._lock(modem.id).locked():
                jobs.append((modem.id, with_config))
        if not jobs:
            await self.update_progress()
            return
        semaphore = asyncio.Semaphore(MAX_PARALLEL_MODEMS)

        async def limited(modem_id: int, with_config: bool) -> None:
            async with semaphore:
                await self.refresh(modem_id, with_config)

        await asyncio.gather(*(limited(modem_id, cfg) for modem_id, cfg in jobs))
        await self.update_progress()

    async def update_progress(self) -> None:
        """Пересчитать процент выполнения пар в идущих лабораторных по свежим снимкам."""
        from heimdall_server.services.lab_progress import refresh_active_launches

        async with self._sessionmaker() as db:
            await refresh_active_launches(db, self._settings)

    def _lock(self, modem_id: int) -> asyncio.Lock:
        return self._locks.setdefault(modem_id, asyncio.Lock())

    async def refresh(self, modem_id: int, with_config: bool = True) -> None:
        """Опросить модем сейчас и сохранить результат. Ждёт, если опрос уже идёт."""
        async with self._lock(modem_id):
            async with self._sessionmaker() as db:
                modem = await db.get(LabModem, modem_id)
                if modem is None:
                    return
                address = modem.address
            snapshot: UhpSnapshot | None = None
            error: str | None = None
            config_error: str | None = None
            try:
                async with httpx.AsyncClient(transport=self.transport, **HTTP_OPTIONS) as http:
                    client = UhpClient(modem_base_url(address), http, self._settings.uhp_timeout_s)
                    status = await client.read_status()
                    config = None
                    if with_config:
                        # Не успел отдать настройки — состояние всё равно сохраняем,
                        # настройки перечитаем на следующем опросе (config_at не обновится).
                        try:
                            config = await client.read_config()
                        except (UhpUnavailableError, UhpPageError) as exc:
                            config_error = f"Настройки не прочитаны: {exc}"
                    snapshot = UhpSnapshot(
                        observed_at=datetime.now(UTC), status=status, config=config
                    )
            except UhpUnavailableError as exc:
                error = f"Модем не отвечает: {exc}"
            except UhpPageError as exc:
                error = f"Страница модема не распознана: {exc}"
            except Exception as exc:  # неожиданный ответ не должен ронять опрос остальных
                log.exception("Ошибка опроса модема %s", address)
                error = f"Ошибка опроса: {exc.__class__.__name__}"
            await self._store(modem_id, address, snapshot, error, config_error)

    async def _store(
        self,
        modem_id: int,
        address: str,
        snapshot: UhpSnapshot | None,
        error: str | None,
        config_error: str | None = None,
    ) -> None:
        now = datetime.now(UTC)
        async with self._sessionmaker() as db:
            modem = await db.get(LabModem, modem_id)
            if modem is None or modem.address != address:
                return  # модем удалили или сменили адрес, пока шёл опрос
            if snapshot is not None:
                overview = snapshot.status.overview
                if modem.serial_number and modem.serial_number != overview.serial_number:
                    error = (
                        f"По адресу {address} отвечает другой модем: SN {overview.serial_number}, "
                        f"а в справочнике SN {modem.serial_number}"
                    )
                    snapshot = None
                    modem.wrong_device = True
            if snapshot is None:
                modem.last_error = error
                modem.last_error_at = now
            else:
                overview = snapshot.status.overview
                modem.serial_number = overview.serial_number
                modem.model = overview.model
                modem.software_version = overview.software_version
                modem.status = snapshot.status.model_dump(mode="json")
                modem.status_at = now
                if snapshot.config is not None:
                    modem.config = snapshot.config.model_dump(mode="json")
                    modem.config_at = now
                    modem.config_error = None
                elif config_error is not None:
                    modem.config_error = config_error
                modem.wrong_device = False
            await db.commit()
