"""Состояние эмулятора радиостанции: питание, частота, режим и передача.

Модуль не зависит от Qt и сети, поэтому его можно проверять без экрана.
"""

from dataclasses import dataclass

# Совпадает с серверными значениями RadioMode и диапазоном частот.
MODES = ("USB", "LSB", "AM", "FM", "CW")
MIN_FREQUENCY_KHZ = 1
MAX_FREQUENCY_KHZ = 300_000
DEFAULT_FREQUENCY_KHZ = 14_250
MIN_TRANSMISSION_MS = 1
MAX_TRANSMISSION_MS = 60_000

PROTOCOL = "radio-emulator"


@dataclass(frozen=True)
class Transmission:
    """Одна передача в эфир: на какой частоте, в каком режиме и сколько длилась."""

    frequency_khz: int
    mode: str
    duration_ms: int

    def payload(self) -> dict[str, object]:
        return {
            "frequency_khz": self.frequency_khz,
            "mode": self.mode,
            "duration_ms": self.duration_ms,
        }


class RadioStation:
    def __init__(self) -> None:
        self.powered = False
        self.frequency_khz = DEFAULT_FREQUENCY_KHZ
        self.mode = "USB"
        self.ptt = False
        self._ptt_started_ms: int | None = None

    def set_power(self, on: bool) -> None:
        self.powered = on
        if not on:
            # Выключенная станция не передаёт: незавершённая передача отбрасывается.
            self.ptt = False
            self._ptt_started_ms = None

    def tune(self, frequency_khz: int) -> None:
        if not MIN_FREQUENCY_KHZ <= frequency_khz <= MAX_FREQUENCY_KHZ:
            raise ValueError(f"Частота вне диапазона {MIN_FREQUENCY_KHZ}–{MAX_FREQUENCY_KHZ} кГц")
        self.frequency_khz = frequency_khz

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(f"Неизвестный режим: {mode}")
        self.mode = mode

    def press_ptt(self, now_ms: int) -> bool:
        if not self.powered or self.ptt:
            return False
        self.ptt = True
        self._ptt_started_ms = now_ms
        return True

    def release_ptt(self, now_ms: int) -> Transmission | None:
        started = self._ptt_started_ms
        self.ptt = False
        self._ptt_started_ms = None
        if started is None:
            return None
        duration = min(MAX_TRANSMISSION_MS, max(MIN_TRANSMISSION_MS, now_ms - started))
        return Transmission(self.frequency_khz, self.mode, duration)

    def snapshot(self, observed_at: str) -> dict[str, object]:
        """Состояние станции в формате события radio_state."""
        return {
            "protocol": PROTOCOL,
            "powered": self.powered,
            "frequency_khz": self.frequency_khz,
            "mode": self.mode,
            "ptt": self.ptt,
            "observed_at": observed_at,
        }
