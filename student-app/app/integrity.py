"""Контроль честности на тесте: когда сообщать серверу, что обучающийся пытался списать.

Пока идёт попытка, окно теста — на весь экран и поверх остальных, закрыть его нельзя. На Windows
дополнительно глушатся клавиши переключения окон и рабочих столов (Alt+Tab, Win, Win+Tab,
Ctrl+Win+←/→, Alt+Esc, Ctrl+Esc). Каждая такая попытка, а также потеря фокуса, сворачивание и выход
из полного экрана уходят на сервер: попытка блокируется, решает преподаватель.

Правила, когда слать событие (те же, что у прежнего клиента на WinUI):
- только пока монитор взведён и попытка в статусе in_progress;
- сразу после взведения — короткая пауза, пока окно разворачивается на весь экран;
- состояние окна засчитывается, только если держится дольше `confirm_delay`: мигание фокуса при
  смене режима окна не считается;
- одно событие на эпизод: эпизод кончается, когда окно снова активно и на весь экран, либо когда
  преподаватель нажал «Продолжить»;
- пока прошлое событие не доставлено, новое не шлётся; при ошибке доставки — повтор.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from dataclasses import dataclass

FOCUS_LOST = "focus_lost"
MINIMIZED = "minimized"
FULLSCREEN_EXIT = "fullscreen_exit"
# Нажал заблокированное сочетание клавиш: Alt+Tab, Win, смена рабочего стола.
BLOCKED_KEYS = "blocked_keys"
# Пытался закрыть программу во время теста.
CLOSE_ATTEMPT = "close_attempt"


@dataclass(frozen=True)
class WindowSnapshot:
    is_active: bool
    is_minimized: bool
    is_full_screen: bool


@dataclass(frozen=True)
class Violation:
    type: str
    description: str


def classify(snapshot: WindowSnapshot) -> Violation | None:
    if snapshot.is_minimized:
        return Violation(MINIMIZED, "Окно теста свёрнуто")
    if not snapshot.is_full_screen:
        return Violation(FULLSCREEN_EXIT, "Окно теста вышло из полноэкранного режима")
    if not snapshot.is_active:
        return Violation(FOCUS_LOST, "Окно теста потеряло фокус")
    return None


class IntegrityMonitor:
    """Решает, слать ли серверу событие. От Qt не зависит: окно сообщает своё состояние."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        arming_grace: float = 1.5,
        confirm_delay: float = 0.4,
    ) -> None:
        self._clock = clock
        self._arming_grace = arming_grace
        self._confirm_delay = confirm_delay
        self.is_armed = False
        self.report_in_flight = False
        self._armed_at = 0.0
        self._abnormal_since: float | None = None
        self._status: str | None = None
        self._episode_open = False

    def arm(self) -> None:
        if self.is_armed:
            return
        self.is_armed = True
        self._armed_at = self._clock()
        self._abnormal_since = None
        self._episode_open = False

    def disarm(self) -> None:
        self.is_armed = False
        self._abnormal_since = None
        self._episode_open = False

    def update_status(self, status: str | None) -> None:
        # «Продолжить»: если обучающийся всё ещё не в окне теста, это уже новый эпизод.
        if self._status == "locked" and status == "in_progress":
            self._episode_open = False
            self._abnormal_since = None
        self._status = status

    @property
    def episode_open(self) -> bool:
        return self._episode_open

    def _may_report(self) -> bool:
        return (
            self.is_armed
            and self._status == "in_progress"
            and self._clock() - self._armed_at >= self._arming_grace
            and not self.report_in_flight
        )

    def evaluate(self, snapshot: WindowSnapshot) -> Violation | None:
        violation = classify(snapshot)
        if violation is None:
            self._episode_open = False
            self._abnormal_since = None
            return None
        now = self._clock()
        if self._abnormal_since is None:
            self._abnormal_since = now
        if (
            not self._may_report()
            or now - self._abnormal_since < self._confirm_delay
            or self._episode_open
        ):
            return None
        self._episode_open = True
        self.report_in_flight = True
        return violation

    def explicit(self, violation: Violation) -> Violation | None:
        """Нарушение, которое видно сразу: заблокированные клавиши, попытка закрыть программу."""
        if not self._may_report():
            return None
        self.report_in_flight = True
        return violation

    def report_completed(self, delivered: bool) -> None:
        self.report_in_flight = False
        if not delivered:
            self._episode_open = False


# --- Windows: перехват клавиш переключения окон и рабочих столов ---

VK_TAB = 0x09
VK_ESCAPE = 0x1B
VK_F4 = 0x73
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_CONTROL = 0x11
LLKHF_ALTDOWN = 0x20
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104


def is_blocked_key(vk: int, *, alt: bool, ctrl: bool) -> bool:
    """Сочетания, которыми уходят из окна теста: их нажатие глушится и засчитывается попыткой."""
    if vk in (VK_LWIN, VK_RWIN):
        return True  # Пуск, Win+Tab, Win+D, Ctrl+Win+←/→ — всё начинается с Win
    if alt and vk in (VK_TAB, VK_ESCAPE, VK_F4):
        return True
    return ctrl and vk == VK_ESCAPE


class KeyboardGuard:
    """Низкоуровневый перехватчик клавиатуры Windows на время теста. На других системах — пустой.

    Хук ставится в главном потоке: его сообщения разбирает цикл событий Qt. Ctrl+Alt+Del
    перехватить нельзя — уход в диспетчер задач всё равно виден как потеря фокуса.
    """

    def __init__(self, on_blocked: Callable[[], None]) -> None:
        self._on_blocked = on_blocked
        self._hook = None
        self._proc = None

    @property
    def active(self) -> bool:
        return self._hook is not None

    def start(self) -> None:
        if self._hook is not None or sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [
                ("vkCode", wintypes.DWORD),
                ("scanCode", wintypes.DWORD),
                ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        hook_proc = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
        )
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.CallNextHookEx.argtypes = [
            wintypes.HHOOK,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int,
            hook_proc,
            wintypes.HINSTANCE,
            wintypes.DWORD,
        ]
        user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        def proc(code: int, wparam: int, lparam: int) -> int:
            if code == 0:
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                alt = bool(info.flags & LLKHF_ALTDOWN)
                ctrl = bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
                if is_blocked_key(info.vkCode, alt=alt, ctrl=ctrl):
                    if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        try:
                            self._on_blocked()
                        except Exception:  # исключение из хука роняет ввод
                            pass
                    return 1
            return user32.CallNextHookEx(None, code, wparam, lparam)

        self._proc = hook_proc(proc)
        self._user32 = user32
        self._hook = user32.SetWindowsHookExW(13, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            self._proc = None

    def stop(self) -> None:
        if self._hook is None:
            return
        self._user32.UnhookWindowsHookEx(self._hook)
        self._hook = None
        self._proc = None
