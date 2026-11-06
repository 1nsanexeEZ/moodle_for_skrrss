"""Один сорвавшийся опрос — ещё не «нет связи»: состояние модема по времени последних данных."""

from datetime import UTC, datetime, timedelta

from heimdall_server.config import Settings
from heimdall_server.models import LabModem
from heimdall_server.services.modem_poller import ModemPoller, is_down, modem_state

NOW = datetime(2026, 11, 6, 10, 0, tzinfo=UTC)
SETTINGS = Settings(database_url="postgresql+asyncpg://unused/unused")


def _modem(status_age_s: float | None, error_age_s: float | None, wrong: bool = False) -> LabModem:
    return LabModem(
        title="Стол 1",
        address="10.0.0.1",
        status_at=None if status_age_s is None else NOW - timedelta(seconds=status_age_s),
        last_error="Модем не отвечает: /ss37: ConnectTimeout",
        last_error_at=None if error_age_s is None else NOW - timedelta(seconds=error_age_s),
        wrong_device=wrong,
    )


def test_single_failed_poll_keeps_modem_online() -> None:
    modem = _modem(status_age_s=6, error_age_s=1)
    assert not is_down(modem, SETTINGS, NOW)
    assert modem_state(modem, SETTINGS, NOW) == "online"


def test_modem_is_offline_when_data_goes_stale() -> None:
    modem = _modem(status_age_s=60, error_age_s=1)
    assert is_down(modem, SETTINGS, NOW)
    assert modem_state(modem, SETTINGS, NOW) == "offline"
    assert modem_state(_modem(None, 1), SETTINGS, NOW) == "offline"


def test_other_modem_at_address_is_reported_at_once() -> None:
    modem = _modem(status_age_s=6, error_age_s=1, wrong=True)
    assert modem_state(modem, SETTINGS, NOW) == "wrong_device"


def test_recovered_modem_is_online() -> None:
    assert modem_state(_modem(status_age_s=1, error_age_s=6), SETTINGS, NOW) == "online"


def test_unreachable_modem_is_retried_soon() -> None:
    """После переподключения кабеля модем должен быстро вернуться на монитор."""
    poller = ModemPoller(None, SETTINGS)  # type: ignore[arg-type]
    assert poller._due(_modem(status_age_s=60, error_age_s=5), NOW) == (False, True)
    assert poller._due(_modem(status_age_s=60, error_age_s=10), NOW) == (True, True)
    # На связи — в обычном темпе, не дожидаясь этого интервала.
    assert poller._due(_modem(status_age_s=5, error_age_s=1), NOW)[0] is True
