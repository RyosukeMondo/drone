import pytest

from dronectl.watchdog import Watchdog


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_trips_after_timeout_and_latches():
    clock = FakeClock()
    wd = Watchdog(0.5, clock)
    clock.t = 0.4
    assert not wd.check()
    clock.t = 0.6
    assert wd.check()
    wd.kick()
    assert wd.check(), "a late kick must not un-trip the watchdog"


def test_kicks_keep_it_alive():
    clock = FakeClock()
    wd = Watchdog(0.5, clock)
    for _ in range(20):
        clock.t += 0.1
        wd.kick()
        assert not wd.check()


def test_rejects_nonpositive_timeout():
    with pytest.raises(ValueError):
        Watchdog(0)


def test_stop_disarms_for_good():
    clock = FakeClock()
    wd = Watchdog(0.5, clock)
    wd.stop()
    clock.t = 10.0
    assert not wd.check()
