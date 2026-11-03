"""ASGI-приложение эмулятора: один экземпляр — один модем на своём порту.

Как и у настоящего модема, всё делается GET-запросами: страницы `c..`/`ss..` показывают,
формы отправляются на `cw2`, `cB3`, `cR3`, … и применяют настройки, `/z` сохраняет конфиг.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route as StarletteRoute

from heimdall_server.uhp.emulator import render
from heimdall_server.uhp.emulator.state import (
    C_BAND_TRANSLATION_KHZ,
    MODCODS,
    MODES,
    Air,
    EmulatedModem,
    Medium,
    Profile,
    RfInterface,
    Route,
    configure_ready_pair,
)

Params = dict[str, str]

# Готовые пары на общей среде разнесены по частоте, чтобы не мешать друг другу.
READY_PAIR_STEP_KHZ = 50_000


def _int(params: Params, name: str, current: int, low: int, high: int) -> int:
    """Число из формы; неверное или вне диапазона оставляет прежнее значение, как модем."""
    try:
        value = int(params.get(name, "").strip())
    except ValueError:
        return current
    return value if low <= value <= high else current


def _flag(params: Params, name: str) -> bool:
    return params.get(name) == "1"


def _profile(modem: EmulatedModem, params: Params) -> Profile:
    return modem.config.profile(_int(params, "da", 1, 1, 8))


def _apply_rf(params: Params, rf: RfInterface, names: dict[str, str]) -> None:
    rf.lo_khz = _int(params, names["lo"], rf.lo_khz, 0, 35_000_000)
    if rf.lo_khz and rf.lo_khz < 2_675_000:
        rf.lo_khz = 0
    rf.spectral_inversion = _flag(params, names["inv"])
    rf.adjust_khz = _int(params, names["adj"], rf.adjust_khz, 0, 4095)
    if "ref" in names:
        rf.ref_10mhz = _flag(params, names["ref"])


def apply_site_setup(modem: EmulatedModem, params: Params) -> None:
    site = modem.config.site
    site.name = params.get("td", site.name).strip()[:20] or site.name
    site.latitude = (params.get("du", "0"), params.get("dv", "0"), _int(params, "dw", 0, 0, 1))
    site.longitude = (params.get("dx", "0"), params.get("dy", "0"), _int(params, "dz", 0, 0, 1))
    _apply_rf(params, site.rx1, {"lo": "df", "ref": "do", "inv": "dp", "adj": "dr"})
    _apply_rf(params, site.rx2, {"lo": "de", "inv": "dm", "adj": "dq"})
    _apply_rf(params, site.transmit, {"lo": "dd", "ref": "dh", "inv": "di", "adj": "dk"})
    site.rx1.power = site.rx2.power = _flag(params, "dn")
    site.transmit.power = _flag(params, "dg")
    site.search_bw_khz = _int(params, "dt", site.search_bw_khz, 0, 10_000)
    site.net_id = _int(params, "dc", site.net_id, 0, 255)
    site.rf_id = _int(params, "db", site.rf_id, 0, 255)
    site.tdma_search = _int(params, "ds", site.tdma_search, 0, 3)
    site.far_end_cn = _int(params, "dl", site.far_end_cn, 0, 30)


def apply_profiles_autorun(modem: EmulatedModem, params: Params) -> None:
    for name, profile in zip(render.PROFILE_AUTORUN_FIELDS, modem.config.profiles, strict=True):
        profile.autorun = _flag(params, name)


def apply_profile_basic(modem: EmulatedModem, params: Params) -> None:
    profile = _profile(modem, params)
    if "tb" in params:  # Copy в другой профиль
        target = modem.config.profile(_int(params, "df", 2, 2, 8))
        source = vars(profile) | {"number": target.number}
        for key, value in source.items():
            setattr(target, key, value)
        return
    mode = _int(params, "dd", profile.mode, 0, 19)
    profile.mode = mode if mode in MODES else profile.mode
    profile.valid = _flag(params, "db") and profile.mode != 0
    profile.autorun = _flag(params, "dc")
    profile.timeout_s = _int(params, "de", profile.timeout_s, 10, 250)
    profile.title = params.get("ta", "").strip()[:11]


def apply_profile_rx(modem: EmulatedModem, params: Params) -> None:
    profile = _profile(modem, params)
    profile.check_rx = _flag(params, "de")
    profile.dem1_enabled = _flag(params, "df")
    profile.dem1_input = _int(params, "dj", profile.dem1_input, 0, 1)
    profile.rx_frequency_khz = _int(params, "db", profile.rx_frequency_khz, 950_000, 32_000_000)
    profile.rx_symbol_rate = _int(params, "dc", profile.rx_symbol_rate, 300, 200_000)
    profile.rx_slice = _int(params, "dm", profile.rx_slice, 0, 250)
    profile.dem2_enabled = _flag(params, "dg")
    profile.dem2_input = _int(params, "dk", profile.dem2_input, 0, 1)
    profile.dem2_frequency_khz = _int(params, "dh", profile.dem2_frequency_khz, 950_000, 32_000_000)
    profile.dem2_symbol_rate = _int(params, "di", profile.dem2_symbol_rate, 300, 200_000)
    profile.lnb_13v = params.get("dl") == "1"


def apply_profile_tx(modem: EmulatedModem, params: Params) -> None:
    profile = _profile(modem, params)
    profile.tx_frequency_khz = _int(params, "db", profile.tx_frequency_khz, 950_000, 32_000_000)
    profile.tx_symbol_rate = _int(params, "dc", profile.tx_symbol_rate, 300, 200_000)
    modcod = _int(params, "de", profile.modcod, 1, 27)
    profile.modcod = modcod if modcod in MODCODS else profile.modcod
    profile.pilots = _flag(params, "dg")
    profile.rolloff_5 = params.get("df") == "1"


def apply_profile_modulator(modem: EmulatedModem, params: Params) -> None:
    profile = _profile(modem, params)
    profile.tx_on = _flag(params, "dd")
    profile.tx_level_int = _int(params, "db", profile.tx_level_int, 1, 46)
    profile.tx_level_dec = _int(params, "dc", profile.tx_level_dec, 0, 9)
    step = {"▴": -1, "▾": 1}  # ▴ — мощнее (меньше «−dBm»), ▾ — слабее
    if params.get("ta") in step:
        profile.tx_level_int = min(46, max(1, profile.tx_level_int + step[params["ta"]]))


def apply_profile_tlc(modem: EmulatedModem, params: Params) -> None:
    profile = _profile(modem, params)
    profile.tlc_enabled = _flag(params, "dh")
    profile.tlc_max_level = _int(params, "di", profile.tlc_max_level, 1, 46)
    profile.tlc_cn_int = _int(params, "dd", profile.tlc_cn_int, 0, 23)
    profile.tlc_cn_dec = _int(params, "de", profile.tlc_cn_dec, 0, 9)


def apply_profile_acm(modem: EmulatedModem, params: Params) -> None:
    profile = _profile(modem, params)
    profile.acm_enabled = _flag(params, "db")
    modcod = _int(params, "dg", profile.acm_max_modcod, 1, 27)
    profile.acm_max_modcod = modcod if modcod in render.ACM_MAX_MODCODS else profile.acm_max_modcod
    profile.acm_threshold_int = _int(params, "dj", profile.acm_threshold_int, 0, 5)
    profile.acm_threshold_dec = _int(params, "dk", profile.acm_threshold_dec, 0, 9)


def apply_profiles_or_acm(modem: EmulatedModem, params: Params) -> None:
    """У модема на `cA3` уходят две формы: Autorun с /cc3 и TDM ACM профиля (с полем da)."""
    if "da" in params:
        apply_profile_acm(modem, params)
    else:
        apply_profiles_autorun(modem, params)


def _back_from_ca3(params: Params) -> str:
    return f"/ca3?da={params['da']}" if "da" in params else "/cc3"


def apply_add_tx_map(modem: EmulatedModem, params: Params) -> None:
    network = params.get("ia", "").strip()
    mask = _int(params, "ib", 24, 0, 32)
    svlan = _int(params, "dc", 0, 1, 4095)
    if not network or not svlan:
        return
    priority = render.PRIORITIES.get(_int(params, "de", 4, 1, 7), "P4M")
    station = _int(params, "dd", 0, 0, 16_000)
    modem.config.routes.append(
        Route(
            "M",
            f"{network} /{mask}",
            f"Station - {station}",
            svlan=svlan,
            priority=priority,
            title=params.get("ta", "").strip()[:11],
        )
    )


def apply_add_svlan_rx(modem: EmulatedModem, params: Params) -> None:
    svlan = _int(params, "dc", 0, 1, 4095)
    if svlan:
        modem.config.routes.append(
            Route("V", f"Svlan-{svlan}", svlan=svlan, title=params.get("ta", "").strip()[:11])
        )


def apply_delete_route(modem: EmulatedModem, params: Params) -> None:
    index = _int(params, "da", -1, 0, len(modem.config.routes) - 1)
    if index >= 0 and modem.config.routes[index].kind != "A":
        del modem.config.routes[index]


def apply_config_bank(modem: EmulatedModem, params: Params) -> None:
    bank = _int(params, "da", 0, 0, 2)
    if params.get("tc") == "Save" and bank == 0:
        modem.save_config()
    elif params.get("tc") == "Load":
        modem.load_factory() if bank == 2 else modem.load_saved()


@dataclass(frozen=True)
class Action:
    apply: Callable[[EmulatedModem, Params], None]
    back: Callable[[Params], str]


def _back_to(path: str) -> Callable[[Params], str]:
    return lambda _params: path


def _back_to_profile(page: str) -> Callable[[Params], str]:
    return lambda params: f"/{page}?da={params.get('da', '1')}"


ACTIONS: dict[str, Action] = {
    "cw2": Action(apply_site_setup, _back_to("/cc2")),
    "cA3": Action(apply_profiles_or_acm, _back_from_ca3),
    "cB3": Action(apply_profile_basic, _back_to_profile("cb3")),
    "cR3": Action(apply_profile_rx, _back_to_profile("cr3")),
    "cT3": Action(apply_profile_tx, _back_to_profile("ct3")),
    "cM3": Action(apply_profile_modulator, _back_to_profile("cm3")),
    "cL3": Action(apply_profile_tlc, _back_to_profile("cl3")),
    "cM4": Action(apply_add_tx_map, _back_to("/cc4")),
    "cX4": Action(apply_add_svlan_rx, _back_to("/cc4")),
    "cD4": Action(apply_delete_route, _back_to("/cc4")),
    "cw1": Action(apply_config_bank, _back_to("/cc1")),
}


def create_emulator_app(modem: EmulatedModem) -> Starlette:
    def profile_page(page: Callable[[Profile], str]) -> Callable[[Params], str]:
        return lambda params: page(_profile(modem, params))

    pages: dict[str, Callable[[Params], str]] = {
        "": lambda _p: render.index_page(),
        "h": lambda _p: render.header_page(modem),
        "m": lambda _p: render.menu_page(modem),
        "ss40": lambda _p: render.overview_page(modem),
        "ss37": lambda _p: render.unit_page(modem),
        "ss33": lambda _p: render.demodulator_page(modem),
        "ss32": lambda _p: render.modulator_page(modem),
        "ss52": lambda _p: render.log_page(modem),
        "cc2": lambda _p: render.site_setup_page(modem),
        "cc3": lambda _p: render.profiles_page(modem),
        "cb3": profile_page(render.profile_basic_page),
        "cr3": profile_page(render.profile_rx_page),
        "ct3": profile_page(render.profile_tx_page),
        "cm3": profile_page(render.profile_modulator_page),
        "cl3": profile_page(render.profile_tlc_page),
        "ca3": profile_page(render.profile_acm_page),
        "cc4": lambda _p: render.routes_page(modem),
        "cm4": lambda _p: render.add_tx_map_page(),
        "cx4": lambda _p: render.add_svlan_rx_page(),
        "cc1": lambda _p: render.config_banks_page(modem),
    }

    async def handle(request: Request) -> Response:
        name = request.path_params["page"].removesuffix(".htm")
        params = dict(request.query_params)
        if name.endswith(".css"):
            return PlainTextResponse(render.css(name), media_type="text/css")
        if name == "z":
            modem.save_config()
            return HTMLResponse(render.menu_page(modem, saved_note=True))
        if name == "ss52" and "ta" in params:
            if params["ta"].startswith("Clear"):
                modem.log.clear()
            return RedirectResponse("/ss52", status_code=303)
        if name == "ce4":
            index = _int(params, "da", -1, 0, len(modem.config.routes) - 1)
            if index < 0:
                return HTMLResponse("Not found", status_code=404)
            return HTMLResponse(render.route_page(modem, index))
        if name in ACTIONS:
            action = ACTIONS[name]
            action.apply(modem, params)
            return RedirectResponse(action.back(params), status_code=303)
        if name in pages:
            return HTMLResponse(pages[name](params))
        return HTMLResponse("Not found", status_code=404)

    return Starlette(routes=[StarletteRoute("/{page:path}", handle)])


def build_air(
    count: int,
    medium: Medium = "cable",
    translation_khz: int = C_BAND_TRANSLATION_KHZ,
    ready_pairs: int = 0,
    first_ip_octet: int = 101,
) -> Air:
    """Набор модемов с общим «эфиром». Первые `ready_pairs` пар сразу настроены, каждая на
    своих частотах (шаг 50 МГц), чтобы на общей среде пары не мешали друг другу."""
    air = Air(medium, translation_khz)
    for index in range(count):
        air.add(EmulatedModem(f"4990{index + 1:04d}", f"10.0.1.{first_ip_octet + index}"))
    for pair in range(min(ready_pairs, count // 2)):
        first, second = air.modems[2 * pair], air.modems[2 * pair + 1]
        configure_ready_pair(first, second, air, offset_khz=pair * READY_PAIR_STEP_KHZ)
    return air


async def serve(air: Air, host: str, base_port: int) -> None:
    import uvicorn

    servers = [
        uvicorn.Server(
            uvicorn.Config(
                create_emulator_app(modem),
                host=host,
                port=base_port + index,
                log_level="warning",
                access_log=False,
            )
        )
        for index, modem in enumerate(air.modems)
    ]
    await asyncio.gather(*(server.serve() for server in servers))
