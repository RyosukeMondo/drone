"""The observer and the ULog must speak the same mode names, or the
cross-check silently compares apples with oranges (it did: every observer
verdict read "switched to RTL, not a recovery mode")."""

from dronectl.observer import px4_mode_name
from dronectl.verdict import LANDING_MODES, RECOVERY_MODES, Sample, judge


def test_pymavlink_names_map_to_px4_nav_states():
    assert px4_mode_name("RTL") == "AUTO_RTL"
    assert px4_mode_name("LAND") == "AUTO_LAND"
    assert px4_mode_name("LOITER") == "AUTO_LOITER"
    assert px4_mode_name("OFFBOARD") == "OFFBOARD"
    assert px4_mode_name("AUTO_RTL") == "AUTO_RTL"  # idempotent


def test_every_recovery_mode_is_reachable_from_pymavlink():
    reachable = {px4_mode_name(m) for m in ("RTL", "LAND", "LOITER", "DESCEND")}
    assert reachable >= RECOVERY_MODES
    assert reachable >= LANDING_MODES


def test_observer_samples_judge_like_the_ulog():
    def flight(mode_after: str) -> list[Sample]:
        out = []
        for i in range(600):  # 10 Hz, fault at 10 s, RTL from 11 s, lands at 50 s
            t = i * 0.1
            z = -5.0 if t < 50 else 0.0
            out.append(Sample(t, "OFFBOARD" if t < 11 else mode_after, t < 50.5, 0.0, 0.0, z))
        return out

    ulog = judge("x", flight("AUTO_RTL"), 10.0, home=(0, 0))
    seen = judge("x", flight(px4_mode_name("RTL")), 10.0, home=(0, 0))
    assert ulog.outcome == seen.outcome == "safe"
