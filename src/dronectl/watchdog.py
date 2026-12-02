"""Liveness watchdog for the companion's decision loop.

PX4 detects a *silent* companion (setpoint stream stops) on its own, but it
cannot detect a companion that keeps streaming a stale setpoint because its
decision loop hung. This watchdog runs beside the setpoint publisher and trips
when the decision loop has not kicked it within `timeout_s`.
"""

import time
from collections.abc import Callable


class Watchdog:
    def __init__(self, timeout_s: float, clock: Callable[[], float] = time.monotonic):
        if timeout_s <= 0:
            raise ValueError(f"timeout_s must be positive, got {timeout_s}")
        self._timeout_s = timeout_s
        self._clock = clock
        self._last_kick = clock()
        self._tripped = False
        self._stopped = False

    def kick(self) -> None:
        if not self._tripped:
            self._last_kick = self._clock()

    def stop(self) -> None:
        """Disarm for good (the supervised loop ended on purpose). check() stays False."""
        self._stopped = True

    def check(self) -> bool:
        """Return True once the watchdog has tripped. Latches: a late kick does not reset it."""
        if self._stopped:
            return False
        if not self._tripped and self._clock() - self._last_kick > self._timeout_s:
            self._tripped = True
        return self._tripped

    @property
    def stale_for_s(self) -> float:
        return self._clock() - self._last_kick
