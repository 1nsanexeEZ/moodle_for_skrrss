"""Индивидуальные проверки на прочитанных страницах модемов; БД не нужна."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from heimdall_server.config import Settings
from heimdall_server.models import LabModem, LabPair, LabPairModem, LabParticipant
from heimdall_server.services.lab_progress import update_pair
from heimdall_server.services.modem_checks import ModemView, PairProgress, ProgressItem
from heimdall_server.services.rm2_progress import default_assignment as rm2_assignment
from heimdall_server.services.rm3_progress import default_assignment as rm3_assignment
from heimdall_server.services.scpc_progress import Link
from heimdall_server.services.solo_progress import evaluate_solo
from heimdall_server.uhp.client import UhpClient

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _clean_state():
    yield


async def _view(
    folder: str, *, configured_tx: bool = False, reported_tx: str = "OFF", return_tx: str = "OFF"
) -> ModemView:
    def page(request: httpx.Request) -> httpx.Response:
        name = request.url.raw_path.decode().lstrip("/").replace("?da=", "_").replace("&dA=", "_rc")
        path = FIXTURES / folder / f"{name}.html"
        if not path.is_file():
            return httpx.Response(404)
        content = path.read_text("utf-8")
        if name == "ss32":
            content = content.replace("interface is UP", "interface is DOWN")
            content = content.replace("TX: ON", "TX: OFF").replace("TX: OFF", f"TX: {reported_tx}")
        if name == "cq3_1_rc0":
            content = content.replace(
                "<OPTION value=1  selected>ON</OPTION>", "<OPTION value=1 >ON</OPTION>"
            )
            option = {"OFF": 0, "ON": 1, "Pure carrier": 2}.get(return_tx, 0)
            label = return_tx if return_tx != "?" else "OFF"
            content = content.replace(
                f"<OPTION value={option} >{label}</OPTION>",
                f"<OPTION value={option}  selected>{return_tx}</OPTION>",
            )
        return httpx.Response(200, text=content)

    async with httpx.AsyncClient(transport=httpx.MockTransport(page)) as http:
        snapshot = await UhpClient("http://modem", http).read_snapshot()
    status = snapshot.status
    status = status.model_copy(
        update={
            "unit": status.unit.model_copy(update={"state": "Acquisition", "station_number": None}),
            "demodulator": status.demodulator.model_copy(update={"is_up": False, "cn_db": None}),
            "overview": status.overview.model_copy(update={"interfaces": []}),
            "hub_stations": [],
        }
    )
    config = snapshot.config
    assert config is not None and config.active_profile is not None
    profile = config.active_profile
    if profile.modulator is not None:
        profile = profile.model_copy(
            update={"modulator": profile.modulator.model_copy(update={"tx_on": configured_tx})}
        )
    return ModemView(folder, True, status, config.model_copy(update={"active_profile": profile}))


def _items(progress: PairProgress) -> dict[str, ProgressItem]:
    return {item.key: item for stage in progress.stages for item in stage.items}


@pytest.mark.parametrize(
    ("age", "error", "complete"), [(1, None, True), (60, None, False), (1, "Ошибка опроса", False)]
)
async def test_solo_grading_requires_recent_config(age, error, complete):
    view = await _view("r448tn_c_station1")
    assert view.status is not None and view.config is not None
    now = datetime.now(UTC)
    modem = LabModem(
        title=view.title,
        status=view.status.model_dump(),
        status_at=now,
        config=view.config.model_dump(),
        config_at=now - timedelta(seconds=age),
        config_error=error,
    )
    pair = LabPair(
        members=[LabParticipant(student_id=1)],
        modems=[
            LabPairModem(
                position=1, modem=modem, modem_title=view.title, role="station1", student_id=1
            )
        ],
    )
    update_pair(pair, Link(medium="bus"), [], Settings(), now, "r448tn", solo=True)
    assert (pair.progress_percent == 100) is complete
    assert (pair.completed_at is not None) is complete


@pytest.mark.parametrize("role", ["station1", "station2"])
async def test_rm1_completes_without_a_peer_or_carrier(role):
    view = await _view(f"r448tn_c_{role}")
    progress = evaluate_solo("r448tn", role, view, None)
    assert {key: item.hint for key, item in _items(progress).items() if not item.ok} == {}
    assert (progress.stage, progress.percent, progress.link_up, progress.link_state) == (
        "done",
        100,
        False,
        None,
    )
    assert all(item.owners == [role] for item in _items(progress).values())


@pytest.mark.parametrize(
    ("config_tx", "reported_tx", "expected"),
    [(True, "OFF", False), (False, "ON", False), (False, "?", None)],
)
async def test_rm1_requires_positive_evidence_tx_is_off(config_tx, reported_tx, expected):
    view = await _view("r448tn_c_station1", configured_tx=config_tx, reported_tx=reported_tx)
    progress = evaluate_solo("r448tn", "station1", view, None)
    assert _items(progress)["txoff_station1"].ok is expected
    assert progress.stage != "done" and progress.percent < 100


async def test_rm1_does_not_complete_from_offline_cached_data():
    view = replace(await _view("r448tn_c_station1"), online=False)
    progress = evaluate_solo("r448tn", "station1", view, None)
    assert _items(progress)["txoff_station1"].ok is None
    assert progress.stage != "done" and progress.percent < 100


@pytest.mark.parametrize("role", ["rm2_hub", "rm2_inroute", "rm2_station1", "rm2_station2"])
async def test_rm2_completes_each_role_with_only_local_configuration(role):
    view = await _view(role, reported_tx="?" if role == "rm2_inroute" else "OFF")
    progress = evaluate_solo("p2mp", role, view, _rm2_fixture_assignment())
    items = _items(progress)
    assert {key: item.hint for key, item in items.items() if not item.ok} == {}
    assert (progress.stage, progress.percent, progress.link_up) == ("done", 100, False)
    assert (f"return_{role}" in items) == (role in {"rm2_hub", "rm2_inroute"})
    assert (f"tx_{role}" in items) == (role == "rm2_hub")
    assert all(item.owners == [role] for item in items.values())


@pytest.mark.parametrize(("reported_tx", "expected"), [("ON", False), ("?", None)])
async def test_rm2_station_without_a_local_switch_still_requires_verified_off(
    reported_tx, expected
):
    view = await _view("rm2_station1", reported_tx=reported_tx)
    assert view.profile is not None and view.profile.modulator is None
    progress = evaluate_solo("p2mp", "rm2_station1", view, None)
    assert _items(progress)["txoff_rm2_station1"].ok is expected
    assert progress.stage != "done" and progress.percent < 100


async def test_rm2_inroute_cannot_complete_with_unexpected_tx_active():
    view = await _view("rm2_inroute", reported_tx="ON")
    progress = evaluate_solo("p2mp", "rm2_inroute", view, None)
    assert _items(progress)["txoff_rm2_inroute"].ok is False
    assert progress.stage != "done" and progress.percent < 100


async def test_rm2_hub_checks_locally_configured_return_channel_against_chosen_plan():
    view = await _view("rm2_hub")
    assignment = _rm2_fixture_assignment()
    assignment["station1"]["tx_khz"] = 6_113_700
    progress = evaluate_solo("p2mp", "rm2_hub", view, assignment)
    assert {key for key, item in _items(progress).items() if not item.ok} == {"return_rm2_hub"}
    assert "6113700" in (_items(progress)["return_rm2_hub"].hint or "")
    assert progress.stage != "done" and progress.percent < 100


def _rm2_fixture_assignment() -> dict:
    # Учебные сети на исторических снимках расположены не так, как в новом плане № 1.
    assignment = rm2_assignment().model_dump()
    for role, subnet in (("station1", 5), ("station2", 6)):
        assignment[role].update(ip_address=f"192.168.{subnet}.1", svlan=subnet, pc_address=None)
    return assignment


def _rm3_fixture_assignment() -> dict:
    assignment = rm3_assignment().model_dump()
    for role, subnet in (("station1", 4), ("station3", 2)):
        assignment[role].update(
            ip_address=f"192.168.{subnet}.1", svlan=subnet, pc_address=f"192.168.{subnet}.2"
        )
    return assignment


@pytest.mark.parametrize("role", ["rm3_hub", "rm3_station1", "rm3_station2", "rm3_station3"])
async def test_rm3_completes_each_role_without_acquisition_or_remote_station_serials(role):
    view = await _view(role)
    if role == "rm3_hub":
        assert view.config is not None and view.config.station_table is not None
        table = view.config.station_table.model_copy(update={"stations": []})
        view = replace(view, config=view.config.model_copy(update={"station_table": table}))
    progress = evaluate_solo("star", role, view, _rm3_fixture_assignment())
    items = _items(progress)
    assert {key: item.hint for key, item in items.items() if not item.ok} == {}
    assert (progress.stage, progress.percent, progress.link_up) == ("done", 100, False)
    assert (f"tx_{role}" in items) == (role == "rm3_hub")
    assert (f"tdma_ch1_{role}" in items) == (role == "rm3_hub")
    assert all(item.owners == [role] for item in items.values())


async def test_rm3_hub_checks_tdma_frequencies_against_chosen_plan():
    view = await _view("rm3_hub")
    assignment = _rm3_fixture_assignment()
    assignment["tdma1"]["tx_khz"] = 14_158_500
    progress = evaluate_solo("star", "rm3_hub", view, assignment)
    assert {key for key, item in _items(progress).items() if not item.ok} == {"tdma_ch1_rm3_hub"}


async def test_rm3_station_checks_configured_tx_level_even_with_tx_off():
    view = await _view("rm3_station1")
    assert (
        view.config is not None and view.profile is not None and view.profile.modulator is not None
    )
    modulator = view.profile.modulator.model_copy(update={"tx_level_dbm": -30})
    profile = view.profile.model_copy(update={"modulator": modulator})
    view = replace(view, config=view.config.model_copy(update={"active_profile": profile}))
    progress = evaluate_solo("star", "rm3_station1", view, _rm3_fixture_assignment())
    assert {key for key, item in _items(progress).items() if not item.ok} == {
        "txlevel_rm3_station1"
    }


async def test_rm2_inroute_exemption_requires_modem_to_report_inroute_mode():
    view = await _view("rm2_inroute", reported_tx="?")
    assert view.status is not None
    unit = view.status.unit.model_copy(update={"mode": "DAMA hub"})
    view = replace(view, status=view.status.model_copy(update={"unit": unit}))
    progress = evaluate_solo("p2mp", "rm2_inroute", view, _rm2_fixture_assignment())
    assert _items(progress)["txoff_rm2_inroute"].ok is None
    assert progress.stage != "done" and progress.percent < 100


@pytest.mark.parametrize("rx_change", [{"demodulator1_enabled": False}, {"input": "RX-2"}])
async def test_rm2_inroute_checks_local_demodulator_and_input(rx_change):
    view = await _view("rm2_inroute")
    assert view.config is not None and view.profile is not None
    rx = view.profile.rx.model_copy(update=rx_change)
    profile = view.profile.model_copy(update={"rx": rx})
    view = replace(view, config=view.config.model_copy(update={"active_profile": profile}))
    progress = evaluate_solo("p2mp", "rm2_inroute", view, _rm2_fixture_assignment())
    assert not _items(progress)["rx_rm2_inroute"].ok
    assert progress.stage != "done" and progress.percent < 100


async def test_rm1_checks_local_routes_against_selected_assignment():
    from heimdall_server.services.r448tn_progress import default_assignment

    view = await _view("r448tn_c_station1")
    assignment = default_assignment().model_dump()
    assignment["station2"].update(ip_address="192.168.42.1", pc_address="192.168.42.2", svlan=42)
    progress = evaluate_solo("r448tn", "station1", view, assignment)
    assert {key for key, item in _items(progress).items() if not item.ok} == {
        "txmap_station1",
        "svlanrx_station1",
    }
    assert progress.stage == "routing" and progress.percent < 100


@pytest.mark.parametrize(
    ("return_tx", "expected"), [("ON", False), ("Pure carrier", False), ("?", None)]
)
async def test_rm2_hub_requires_confirmed_return_channel_tx_off(return_tx, expected):
    view = await _view("rm2_hub", return_tx=return_tx)
    progress = evaluate_solo("p2mp", "rm2_hub", view, _rm2_fixture_assignment())
    assert _items(progress)["return_rm2_hub"].ok is expected
    assert progress.stage != "done" and progress.percent < 100


@pytest.mark.parametrize("missing", ["status", "config"])
async def test_rm2_station_cannot_verify_tx_with_missing_status_or_config(missing):
    view = replace(await _view("rm2_station1"), **{missing: None})
    progress = evaluate_solo("p2mp", "rm2_station1", view, _rm2_fixture_assignment())
    assert _items(progress)["txoff_rm2_station1"].ok is None
    assert progress.stage != "done" and progress.percent < 100


async def test_rm1_does_not_complete_with_status_from_a_different_profile_mode():
    view = await _view("r448tn_c_station1")
    assert view.status is not None
    unit = view.status.unit.model_copy(update={"mode": "DAMA hub"})
    view = replace(view, status=view.status.model_copy(update={"unit": unit}))
    progress = evaluate_solo("r448tn", "station1", view, None)
    assert _items(progress)["running_station1"].ok is False
    assert progress.stage != "done" and progress.percent < 100
