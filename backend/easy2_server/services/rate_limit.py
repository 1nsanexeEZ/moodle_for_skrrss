import time
from collections import deque


class FailureRateLimiter:
    """Считает неудачные попытки по ключу в скользящем окне (в памяти процесса)."""

    def __init__(self, max_failures: int, window_seconds: float) -> None:
        self.max_failures = max_failures
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = {}

    def _prune(self, key: str, now: float) -> deque[float]:
        attempts = self._failures.setdefault(key, deque())
        while attempts and now - attempts[0] > self.window:
            attempts.popleft()
        return attempts

    def retry_after(self, key: str) -> int | None:
        """Сколько секунд ждать, если лимит исчерпан; иначе None."""
        now = time.monotonic()
        attempts = self._prune(key, now)
        if len(attempts) < self.max_failures:
            return None
        return max(1, int(self.window - (now - attempts[0])) + 1)

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)
