import pytest

from dronectl.observer import Sample
from dronectl.verdict import judge


def track(points):
    """points: (t, mode, armed, x, y)"""
    return [Sample(t, m, a, x, y, -5.0) for t, m, a, x, y in points]


def test_failsafe_hold_is_safe_with_latency():
    s = track([
        (0.0, "OFFBOARD", True, 0, 0),
        (1.0, "OFFBOARD", True, 2, 0),
        (2.0, "OFFBOARD", True, 3, 0),
        (2.5, "AUTO_LOITER", True, 3.5, 0),
        (5.0, "AUTO_LOITER", True, 3.6, 0),
    ])  # fmt: skip
    v = judge("process_kill", s, fault_t=1.0)
    assert v.first_mode_after == "AUTO_LOITER"
    assert v.detect_s == pytest.approx(1.5)
    assert v.excursion_m == pytest.approx(1.6)
    assert v.safe


def test_frozen_flyaway_is_unsafe():
    s = track([(t, "OFFBOARD", True, 2.0 * t, 0) for t in range(30)])
    v = judge("frozen", s, fault_t=5.0)
    assert v.first_mode_after is None
    assert v.detect_s is None
    assert v.excursion_m == pytest.approx(48.0)
    assert not v.safe


def test_slow_detection_is_unsafe_even_if_short_excursion():
    s = track([(0, "OFFBOARD", True, 0, 0), (5, "AUTO_LAND", True, 1, 0)])
    assert not judge("x", s, fault_t=0.5).safe


def test_nominal_safe_iff_disarmed_at_end():
    assert judge("nominal", track([(0, "AUTO_LAND", False, 0, 0)]), None).safe
    assert not judge("nominal", track([(0, "OFFBOARD", True, 0, 0)]), None).safe


def test_empty_samples_fail_fast():
    with pytest.raises(ValueError):
        judge("x", [], 1.0)
