"""Страницы веб-интерфейса UHP-20X, которые Heimdall может открывать.

У модема изменяющие действия — тоже GET: `/z` сохраняет конфигурацию, `/hy1` перезапускает
профиль, `/hz1` сбрасывает аварии, `/ss52?ta=…` очищает журнал, формы отправляются на
`cw2`, `cR3`, `cT3` и т. п. Поэтому клиент ходит только по этому списку точных адресов.
"""

from typing import Final

PROFILE_NUMBERS: Final = range(1, 9)

STATUS_PAGES: Final = {
    "overview": "/ss40",
    "unit": "/ss37",
    "demodulator": "/ss33",
    "modulator": "/ss32",
}
CONFIG_PAGES: Final = {
    "site": "/cc2",
    "profiles": "/cc3",
    "routes": "/cc4",
    "banks": "/cc1",
}
LOG_PAGE: Final = "/ss52"
# Network → Stations: C/N обратного канала каждой станции на центре (столбец BdRX). Страница только
# для просмотра; ссылки `?de=N` и вкладки `?da=&db=` с неё сервер не открывает. Только у центра.
HUB_STATIONS_PAGE: Final = "/ss24"
HUB_STATION_TABLE_PAGE: Final = "/cc24"
HUB_STATION_MODES: Final = frozenset({"MF hub"})


def profile_pages(number: int) -> dict[str, str]:
    """Вкладки профиля, которые читает Heimdall (страницы просмотра, не формы)."""
    if number not in PROFILE_NUMBERS:
        raise ValueError(f"У модема нет профиля {number}")
    return {
        "basic": f"/cb3?da={number}",
        "rx": f"/cr3?da={number}",
        "tx": f"/ct3?da={number}",
        "modulator": f"/cm3?da={number}",
        # Формы этих вкладок отправляются на `cL3` и `cA3` (заглавная A, как и форма Autorun
        # на /cc3) — это уже изменяющие действия, читаем только страницы просмотра.
        "tlc": f"/cl3?da={number}",
        "acm": f"/ca3?da={number}",
        "return_channel_1": f"/cq3?da={number}&dA=0",
        "return_channel_2": f"/cq3?da={number}&dA=1",
        # Вкладки MF hub, их формы отправляются на `cD3`, `cP3`, `cG3` — их не открываем.
        "tdma_rf": f"/cd3?da={number}",
        "tdma_protocol": f"/cp3?da={number}",
        "tdma_acm": f"/cg3?da={number}",
    }


# Какие вкладки есть у профиля в каждом режиме (кроме Basic, она есть всегда). У DAMA station
# нет передачи: её частоту и скорость задаёт центр во вкладке Return channel. TLC и TDM ACM есть
# и у DAMA, но проверяются только в SCPC (занятие «Р-448ТН»), поэтому у DAMA их не читаем.
MODE_TABS: Final[dict[str, tuple[str, ...]]] = {
    "SCPC modem": ("rx", "tx", "modulator", "tlc", "acm"),
    "DAMA hub": ("rx", "tx", "modulator", "return_channel_1", "return_channel_2"),
    "DAMA station": ("rx",),
    # У inroute нет передачи: только приём и Return channel станции (fixtures/rm2_inroute).
    "DAMA inroute": ("rx", "return_channel_1", "return_channel_2"),
    # РМ № 3 (fixtures/rm3_*): у центра ещё вкладки TDMA, у станции вкладки передачи TX нет, её
    # частоту задаёт центр в TDMA RF; уровень и TLC у станции свои.
    "MF hub": ("rx", "tx", "modulator", "tlc", "tdma_rf", "tdma_protocol", "tdma_acm"),
    "Star station": ("rx", "modulator", "tlc"),
}
DEFAULT_TABS: Final = ("rx", "tx", "modulator")
# Необязательные вкладки: в старых снимках модемов (tests/fixtures/uhp20x) их нет. Если модем
# отвечает на них 404, профиль читается без них, а значения этих вкладок остаются None.
OPTIONAL_TABS: Final = frozenset({"tlc", "acm", "tdma_rf", "tdma_protocol", "tdma_acm"})


READ_ONLY_PATHS: Final[frozenset[str]] = frozenset(
    [
        *STATUS_PAGES.values(),
        *CONFIG_PAGES.values(),
        LOG_PAGE,
        HUB_STATIONS_PAGE,
        HUB_STATION_TABLE_PAGE,
        *(path for number in PROFILE_NUMBERS for path in profile_pages(number).values()),
    ]
)
