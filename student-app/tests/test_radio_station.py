import pytest

from app.radio.station import MAX_TRANSMISSION_MS, MIN_TRANSMISSION_MS, RadioStation


def test_station_needs_power_before_transmitting_and_reports_its_state():
    station = RadioStation()
    assert station.press_ptt(0) is False

    station.set_power(True)
    station.tune(7_100)
    station.set_mode("LSB")

    assert station.snapshot("2026-10-14T10:00:00+00:00") == {
        "protocol": "radio-emulator",
        "powered": True,
        "frequency_khz": 7_100,
        "mode": "LSB",
        "ptt": False,
        "observed_at": "2026-10-14T10:00:00+00:00",
    }


def test_transmission_reports_frequency_mode_and_clamped_duration():
    station = RadioStation()
    station.set_power(True)
    station.tune(14_250)

    assert station.press_ptt(1_000) is True
    transmission = station.release_ptt(1_010)

    assert transmission is not None
    assert transmission.payload() == {"frequency_khz": 14_250, "mode": "USB", "duration_ms": 10}

    station.press_ptt(0)
    assert station.release_ptt(10_000_000).duration_ms == MAX_TRANSMISSION_MS
    station.press_ptt(5)
    assert station.release_ptt(5).duration_ms == MIN_TRANSMISSION_MS


def test_powering_off_drops_unfinished_transmission():
    station = RadioStation()
    station.set_power(True)
    station.press_ptt(0)

    station.set_power(False)

    assert station.ptt is False
    assert station.release_ptt(100) is None


def test_tune_and_mode_reject_values_outside_the_emulator():
    station = RadioStation()
    with pytest.raises(ValueError):
        station.tune(0)
    with pytest.raises(ValueError):
        station.tune(300_001)
    with pytest.raises(ValueError):
        station.set_mode("SSB")

    assert station.frequency_khz == 14_250
    assert station.mode == "USB"
