"""Асинхронное чтение состояния модема UHP по его веб-интерфейсу.

Запросы к одному модему идут строго по очереди: встроенный веб-сервер модема слабый
(HTTP/1.0, в захвате загрузка CPU доходила до 93 %), параллельные запросы ему вредят.

Вариант веб-интерфейса (`variants.py`) клиент узнаёт по Overview (`/ss40`) и запоминает: поллер
читает состояние и настройки одним клиентом, поэтому Overview дважды не открывается.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx

from heimdall_server.uhp import parser
from heimdall_server.uhp.html import UhpPageError, parse_page
from heimdall_server.uhp.models import (
    UhpConfig,
    UhpHubStation,
    UhpLogEntry,
    UhpProfileConfig,
    UhpProfileSlot,
    UhpSnapshot,
    UhpStatus,
)
from heimdall_server.uhp.pages import (
    CONFIG_PAGES,
    DEFAULT_TABS,
    HUB_STATION_MODES,
    HUB_STATION_TABLE_PAGE,
    HUB_STATIONS_PAGE,
    LOG_PAGE,
    MODE_TABS,
    OPTIONAL_TABS,
    READ_ONLY_PATHS,
    STATUS_PAGES,
    profile_pages,
)
from heimdall_server.uhp.variants import UhpVariant, variant_by_key

DEFAULT_TIMEOUT_S = 15.0
# Ответа на отдельные страницы (например, /cc3) живой модем иногда ждёт секунды, а вот
# соединение он принимает сразу: выключенный модем узнаём быстро, медленного — дожидаемся.
CONNECT_TIMEOUT_S = 3.0
# Модемы всегда в локальной сети аудитории: системный прокси (например, VPN) им только мешает.
HTTP_OPTIONS = {"follow_redirects": False, "trust_env": False}
MAX_PAGE_BYTES = 256 * 1024
# Старый веб-сервер модема (ПО 3.0) иногда не принимает соединение вовремя, особенно когда
# его страницы открыты у студента в браузере. Запрос ещё не ушёл, поэтому повторить безопасно.
CONNECT_ATTEMPTS = 2
CONNECT_RETRY_DELAY_S = 0.5

__all__ = ["UhpClient", "UhpPageError", "UhpUnavailableError", "active_profile_number"]


class UhpUnavailableError(Exception):
    """Модем не ответил или ответил ошибкой HTTP."""


class UhpPageMissingError(UhpUnavailableError):
    """Модем ответил 404: такой страницы у него нет."""


def active_profile_number(slots: list[UhpProfileSlot]) -> int | None:
    """Запущенный профиль; если звёздочки «Run» нет — первый Valid + Autorun."""
    running = next((slot for slot in slots if slot.running), None)
    if running is not None:
        return running.number
    candidate = next((slot for slot in slots if slot.valid and slot.autorun), None)
    return candidate.number if candidate else None


def _parsed[T](path: str, parse: Callable[[str], T], html: str) -> T:
    """Разбор страницы; в ошибке — адрес страницы и начало её текста, чтобы по сообщению на
    вкладке «Модемы» было видно, что модем на самом деле показал."""
    try:
        return parse(html)
    except UhpPageError as error:
        text = " ".join(parse_page(html).text.split())[:300]
        raise UhpPageError(f"{path}: {error}. Модем показал: «{text}»") from error


class UhpClient:
    def __init__(
        self,
        base_url: str,
        http: httpx.AsyncClient | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = http
        self._timeout = httpx.Timeout(timeout_s, connect=min(timeout_s, CONNECT_TIMEOUT_S))
        self.variant: UhpVariant | None = None

    async def _get(self, http: httpx.AsyncClient, path: str) -> str:
        if path not in READ_ONLY_PATHS:
            # Защита от случайного «GET /z» и подобных: у модема это изменяющие действия.
            raise ValueError(f"Страница {path} не входит в список только для чтения")
        for attempt in range(1, CONNECT_ATTEMPTS + 1):
            try:
                response = await http.get(f"{self.base_url}{path}", timeout=self._timeout)
                break
            except (httpx.ConnectTimeout, httpx.ConnectError) as error:
                if attempt == CONNECT_ATTEMPTS:
                    raise UhpUnavailableError(
                        f"{path}: {error.__class__.__name__}: {error}"
                    ) from error
                await asyncio.sleep(CONNECT_RETRY_DELAY_S)
            except httpx.HTTPError as error:
                raise UhpUnavailableError(f"{path}: {error.__class__.__name__}: {error}") from error
        if response.status_code == 404:
            raise UhpPageMissingError(f"{path}: HTTP 404")
        if response.status_code != 200:
            raise UhpUnavailableError(f"{path}: HTTP {response.status_code}")
        if len(response.content) > MAX_PAGE_BYTES:
            raise UhpUnavailableError(f"{path}: ответ больше {MAX_PAGE_BYTES // 1024} КиБ")
        return response.content.decode("utf-8", "replace")

    async def _get_optional(self, http: httpx.AsyncClient, path: str) -> str | None:
        """Необязательная страница: на 404 — None, остальные ошибки — как у `_get`."""
        try:
            return await self._get(http, path)
        except UhpPageMissingError:
            return None

    async def _with_http[T](self, action: Callable[[httpx.AsyncClient], Awaitable[T]]) -> T:
        if self._http is not None:
            return await action(self._http)
        async with httpx.AsyncClient(**HTTP_OPTIONS) as http:
            return await action(http)

    async def _variant(self, http: httpx.AsyncClient) -> UhpVariant:
        if self.variant is None:
            overview = await self._get(http, STATUS_PAGES["overview"])
            self.variant = parser.overview_variant(overview)
        return self.variant

    async def _status(self, http: httpx.AsyncClient) -> UhpStatus:
        pages = {name: await self._get(http, path) for name, path in STATUS_PAGES.items()}
        overview = _parsed(STATUS_PAGES["overview"], parser.parse_overview, pages["overview"])
        self.variant = variant_by_key(overview.variant)
        unit = _parsed(STATUS_PAGES["unit"], parser.parse_unit_state, pages["unit"])
        return UhpStatus(
            overview=overview,
            unit=unit,
            demodulator=_parsed(
                STATUS_PAGES["demodulator"], parser.parse_demodulator_status, pages["demodulator"]
            ),
            modulator=_parsed(
                STATUS_PAGES["modulator"], parser.parse_modulator_status, pages["modulator"]
            ),
            hub_stations=await self._hub_stations(http, unit.mode),
        )

    async def _hub_stations(self, http: httpx.AsyncClient, mode: str) -> list[UhpHubStation]:
        """Станции глазами центра. Страница есть только у центра, у других режимов не открываем."""
        if mode not in HUB_STATION_MODES:
            return []
        html = await self._get_optional(http, HUB_STATIONS_PAGE)
        return parser.parse_hub_stations(html) if html is not None else []

    async def _profile(self, http: httpx.AsyncClient, number: int) -> UhpProfileConfig:
        """Basic, а за ней только вкладки, которые есть у профиля в его режиме."""
        variant = await self._variant(http)
        paths = profile_pages(number)
        basic = await self._get(http, paths["basic"])
        mode = parser.parse_profile_mode(basic)
        tabs = MODE_TABS.get(mode, DEFAULT_TABS)
        pages = {tab: await self._get(http, paths[tab]) for tab in tabs if tab not in OPTIONAL_TABS}
        optional = {
            tab: await self._get_optional(http, paths[tab]) for tab in tabs if tab in OPTIONAL_TABS
        }
        return parser.parse_profile(
            basic,
            pages["rx"],
            pages.get("tx"),
            pages.get("modulator"),
            [pages[tab] for tab in ("return_channel_1", "return_channel_2") if tab in pages],
            tlc_html=optional.get("tlc"),
            acm_html=optional.get("acm"),
            variant=variant,
            tdma_rf_html=optional.get("tdma_rf"),
            tdma_protocol_html=optional.get("tdma_protocol"),
            tdma_acm_html=optional.get("tdma_acm"),
        )

    async def _config(self, http: httpx.AsyncClient) -> UhpConfig:
        variant = await self._variant(http)
        pages = {name: await self._get(http, path) for name, path in CONFIG_PAGES.items()}
        profiles = _parsed(CONFIG_PAGES["profiles"], parser.parse_profiles, pages["profiles"])
        number = active_profile_number(profiles)
        profile = await self._profile(http, number) if number else None
        station_table_html = (
            await self._get_optional(http, HUB_STATION_TABLE_PAGE)
            if profile is not None and profile.mode in HUB_STATION_MODES
            else None
        )
        return UhpConfig(
            site=_parsed(
                CONFIG_PAGES["site"],
                lambda html: parser.parse_site_setup(html, variant),
                pages["site"],
            ),
            profiles=profiles,
            active_profile=profile,
            routes=_parsed(CONFIG_PAGES["routes"], parser.parse_routes, pages["routes"]),
            config_banks=_parsed(CONFIG_PAGES["banks"], parser.parse_config_banks, pages["banks"]),
            station_table=(
                _parsed(HUB_STATION_TABLE_PAGE, parser.parse_station_table, station_table_html)
                if station_table_html is not None
                else None
            ),
        )

    async def read_status(self) -> UhpStatus:
        return await self._with_http(self._status)

    async def read_config(self) -> UhpConfig:
        return await self._with_http(self._config)

    async def read_snapshot(self, include_config: bool = True) -> UhpSnapshot:
        async def read(http: httpx.AsyncClient) -> UhpSnapshot:
            status = await self._status(http)
            config = await self._config(http) if include_config else None
            return UhpSnapshot(observed_at=datetime.now(UTC), status=status, config=config)

        return await self._with_http(read)

    async def read_log(self) -> list[UhpLogEntry]:
        async def read(http: httpx.AsyncClient) -> list[UhpLogEntry]:
            return parser.parse_log(await self._get(http, LOG_PAGE))

        return await self._with_http(read)
