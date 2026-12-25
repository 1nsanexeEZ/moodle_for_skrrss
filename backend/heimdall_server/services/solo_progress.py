"""Индивидуальный зачёт по снимку одного модема, без передачи и проверки связи."""

from heimdall_server.services import r448tn_progress as rm1
from heimdall_server.services import rm2_progress as rm2
from heimdall_server.services import rm3_progress as rm3
from heimdall_server.services.modem_checks import (
    ModemView,
    PairProgress,
    ProgressItem,
    build_progress,
    no_data,
)
from heimdall_server.services.scpc_progress import SCPC_MODE

_STAGE_INFO = {
    "safety": ("Передача отключена", 10),
    "site": ("Site setup: настройки трактов", 20),
    "profile": ("Профиль: настройки по заданию", 40),
    "routing": ("IP routing по схеме", 30),
}


def _profile_item(view: ModemView, role: str, mode: str) -> ProgressItem:
    hint = None
    profile = view.profile
    if not view.has_data:
        hint = no_data(view)
    elif profile is None or profile.mode != mode:
        hint = f"Profiles → Basic: выберите режим {mode}"
    elif not (profile.valid and profile.autorun):
        hint = "Profiles → Basic: отметьте Valid и Autorun"
    elif view.status is not None and view.status.unit.mode != profile.mode:
        hint = f"Модем сообщает режим {view.status.unit.mode}, а в профиле задан {profile.mode}"
    return ProgressItem(
        key=f"running_{role}",
        title=f"«{view.title}»: профиль {mode}, Valid и Autorun",
        ok=(hint is None) if view.has_data else None,
        hint=hint,
    )


def _tx_off_item(
    view: ModemView, role: str, *, receive_only_mode: str | None = None, local_switch: bool = True
) -> ProgressItem:
    key, title = f"txoff_{role}", f"«{view.title}»: передача отключена"
    if not view.online or view.status is None:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(view))
    status = view.status.modulator
    interface = view.status.overview.interface("Modulator")
    profile = view.profile
    modulator = profile.modulator if profile else None
    transmitting = status.tx_on or status.is_up or (interface and interface.state.upper() == "UP")
    if modulator is not None and modulator.tx_on:
        hint = "Profiles → Modulator: снимите галку TX on"
    elif transmitting:
        hint = "System → Modulator: передача активна; отключите её"
    elif profile is None:
        return ProgressItem(key=key, title=title, ok=None, hint="Нет данных о настройках профиля")
    elif (
        receive_only_mode is not None and profile.mode == view.status.unit.mode == receive_only_mode
    ):
        return ProgressItem(key=key, title=f"«{view.title}»: роль без передатчика", ok=True)
    elif not status.tx_reported or (local_switch and modulator is None):
        return ProgressItem(
            key=key, title=title, ok=None, hint="Не удалось подтвердить, что TX выключен"
        )
    else:
        hint = None
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def _rm1_items(
    role: str, view: ModemView, assignment: dict | None
) -> dict[str, list[ProgressItem]]:
    number = {"station1": 1, "station2": 2}[role]
    assigned = rm1.PairAssignment.model_validate(assignment) if assignment is not None else None
    plan = rm1.station_plan(number, assigned)
    basic = _profile_item(view, role, SCPC_MODE)
    checks = [
        ("rx", "настройки приёма"),
        ("tx", "настройки передачи"),
        ("adaptive", "TLC и ACM не включены"),
    ]
    hints = (
        (rm1._rx_hint(view, plan), rm1._tx_hint(view, plan), rm1._adaptive_hint(view))
        if view.has_data and view.profile is not None
        else (basic.hint,) * len(checks)
    )
    return {
        "safety": [_tx_off_item(view, role)],
        "site": rm1.site_items(view, role),
        "profile": [
            basic,
            *(
                ProgressItem(
                    key=f"{key}_{role}",
                    title=f"«{view.title}»: {title}",
                    ok=(hint is None) if view.has_data else None,
                    hint=hint,
                )
                for (key, title), hint in zip(checks, hints, strict=True)
            ),
        ],
        "routing": rm1._routing_items(view, role, plan),
    }


def _rm2_return_item(
    view: ModemView, link: rm2.ReturnLink, assignment: rm2.Rm2Assignment
) -> ProgressItem:
    frequency = rm2.link_tx_khz(link, assignment)
    key = f"return_{link.receiver.key}"
    where = "Return channel 1"
    title = f"«{view.title}»: {where}, станция № {link.station_number}, {frequency} кГц"
    if not view.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(view))
    profile = view.profile
    # В индивидуальном задании нет SN другого модема, канал не должен разрешать передачу.
    channel = (
        next((row for row in profile.return_channels if row.index == 0), None) if profile else None
    )
    if channel is None:
        return ProgressItem(key=key, title=title, ok=None, hint=f"Нет данных вкладки {where}")
    if channel.tx_mode_on or channel.tx_mode in {"ON", "Pure carrier"}:
        return ProgressItem(key=key, title=title, ok=False, hint=f"{where}: установите TX mode OFF")
    if channel.tx_mode != "OFF":
        return ProgressItem(
            key=key, title=title, ok=None, hint=f"{where}: не удалось подтвердить TX mode OFF"
        )
    hint = next(
        (
            f"{where}: {field} {wanted} (сейчас {actual})"
            for field, wanted, actual in (
                ("Station number", link.station_number, channel.station_number),
                ("Frequency", frequency, channel.frequency_khz),
                ("SymRate", rm2.RETURN_SYMBOL_RATE_KSPS, channel.symbol_rate_ksps),
            )
            if wanted != actual
        ),
        None,
    )
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def _rm2_items(
    role: rm2.Rm2Role, view: ModemView, assignment: dict | None
) -> dict[str, list[ProgressItem]]:
    assigned = (
        rm2.Rm2Assignment.model_validate(assignment)
        if assignment is not None
        else rm2.default_assignment()
    )
    values = rm2.role_values(role, assigned)
    rx = rm2._rx_item(view, role, values)
    if view.has_data and view.profile is not None:
        settings = view.profile.rx
        where = "Profiles → TDM/SCPC RX"
        if not settings.demodulator1_enabled:
            rx.ok = False
            rx.hint = f"{where}: включите {view.variant.rx_enable_label}"
        elif view.variant.rx_input_select and settings.input != rm1.RX_INPUT:
            rx.ok = False
            rx.hint = f"{where}: Input select {rm1.RX_INPUT} (сейчас {settings.input})"
    profile = [_profile_item(view, role.key, role.mode), rx]
    if role is rm2.HUB:
        forward, _ = rm2._forward_items(view, assigned.hub.tx_khz)
        profile.append(forward)
    profile.extend(
        _rm2_return_item(view, link, assigned) for link in rm2.RETURN_LINKS if link.receiver is role
    )
    return {
        "safety": [
            _tx_off_item(
                view,
                role.key,
                receive_only_mode=None if role.transmits else role.mode,
                local_switch=role is rm2.HUB,
            )
        ],
        "site": rm2._site_items(view, role),
        "profile": profile,
        "routing": [rm2._address_item(view, role), *rm2._routing_items(view, role, values)],
    }


def _rm3_tx_level_item(view: ModemView, role: rm3.Rm3Role, level: int) -> ProgressItem:
    key, title = f"txlevel_{role.key}", f"«{view.title}»: TX level {level} (-dBm)"
    modulator = view.profile.modulator if view.profile else None
    if not view.has_data or modulator is None:
        hint = no_data(view) if not view.has_data else "Нет данных вкладки Modulator"
        return ProgressItem(key=key, title=title, ok=None, hint=hint)
    hint = rm3._differs("Profiles → Modulator", "TX level (-dBm)", level, -modulator.tx_level_dbm)
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def _rm3_station_table_size(view: ModemView) -> ProgressItem:
    where = "Network → Stations"
    size = rm3.STATION_TABLE_SIZE
    key = f"station_table_size_{rm3.HUB.key}"
    title = f"«{view.title}»: {where}, Size (stations) = {size}"
    table = view.config.station_table if view.config else None
    if not view.has_data or table is None:
        return ProgressItem(key=key, title=title, ok=None, hint=f"Нет данных {where}")
    hint = rm3._differs(where, "Size (stations)", size, table.size)
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def _rm3_items(
    role: rm3.Rm3Role, view: ModemView, assignment: dict | None
) -> dict[str, list[ProgressItem]]:
    plan = (
        rm3.assigned_plan(rm3.Rm3Assignment.model_validate(assignment))
        if assignment is not None
        else rm3.REFERENCE_PLAN
    )
    values = rm3.role_values(role, plan)
    profile = [
        _profile_item(view, role.key, role.mode),
        rm3._rx_item(view, role, plan),
        _rm3_tx_level_item(view, role, values.tx_level_db),
        rm3._tlc_item(view, role, values, check_cn_targets=False),
    ]
    if role is rm3.HUB:
        profile.extend([rm3._forward_item(view, plan), *rm3._tdma_items(view, plan)])
        # Размер списка — локальная настройка, SN других модемов в задании нет.
        profile.append(_rm3_station_table_size(view))
    return {
        "safety": [_tx_off_item(view, role.key)],
        "site": rm3._site_items(view, role, plan),
        "profile": profile,
        "routing": rm3._routing_items(view, role, values),
    }


def evaluate_solo(
    topology: str, role: str, view: ModemView, assignment: dict | None
) -> PairProgress:
    """Сверить локальные настройки выбранной роли с заданием (None — план № 1)."""
    rm2_role = next((candidate for candidate in rm2.ROLES if candidate.key == role), None)
    rm3_role = next((candidate for candidate in rm3.ROLES if candidate.key == role), None)
    if topology == "r448tn" and role in ("station1", "station2"):
        items = _rm1_items(role, view, assignment)
    elif topology == rm2.TOPOLOGY and rm2_role is not None:
        items = _rm2_items(rm2_role, view, assignment)
    elif topology == rm3.TOPOLOGY and rm3_role is not None:
        items = _rm3_items(rm3_role, view, assignment)
    else:
        raise ValueError(f"Неизвестная роль {role!r} для топологии {topology!r}")
    stages = [(key, *_STAGE_INFO[key]) for key in items]
    progress = build_progress(stages, items, lambda _: [role], link_stage="safety")
    progress.link_up = False
    return progress
