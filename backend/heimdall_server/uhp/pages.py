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
}
DEFAULT_TABS: Final = ("rx", "tx", "modulator")
# Необязательные вкладки: в старых снимках модемов (tests/fixtures/uhp20x) их нет. Если модем
# отвечает на них 404, профиль читается без них, а флаги tlc_enabled/acm_enabled остаются None.
OPTIONAL_TABS: Final = frozenset({"tlc", "acm"})


READ_ONLY_PATHS: Final[frozenset[str]] = frozenset(
    [
        *STATUS_PAGES.values(),
        *CONFIG_PAGES.values(),
        LOG_PAGE,
        *(path for number in PROFILE_NUMBERS for path in profile_pages(number).values()),
    ]
)
