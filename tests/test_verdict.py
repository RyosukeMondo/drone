import pytest

from dronectl.verdict import Sample, distance_to_segment, judge


def track(points):
    """points: (t, mode, armed, x, y)"""
    return [Sample(t, m, a, x, y, -5.0) for t, m, a, x, y in points]


def test_hold_failsafe_is_safe_with_latency():
    s = track([
        (0.0, "OFFBOARD", True, 10, 3),
        (1.0, "OFFBOARD", True, 10, 5),
        (2.0, "OFFBOARD", True, 10, 7),
        (2.5, "AUTO_LOITER", True, 10, 7.5),
        (5.0, "AUTO_LOITER", True, 10, 7.6),
    ])  # fmt: skip
    v = judge("process_kill", s, fault_t=1.0)
    assert v.first_mode_after == "AUTO_LOITER"
    assert v.detect_s == pytest.approx(1.5)
    assert v.safe


def test_return_to_launch_is_not_penalised_for_flying_home():
    s = track([(0, "OFFBOARD", True, 10, 10)] + [
        (1 + k, "AUTO_RTL", True, 10 - k, 10 - k) for k in range(11)
    ])  # fmt: skip
    v = judge("link_cut", s, fault_t=0.5, home=(0, 0))
    assert v.first_mode_after == "AUTO_RTL"
    assert v.excursion_m == pytest.approx(0, abs=1e-9)
    assert v.safe


def test_frozen_flyaway_is_unsafe():
    s = track([(t, "OFFBOARD", True, 10, 2.0 * t) for t in range(30)])
    v = judge("frozen", s, fault_t=5.0, home=(0, 0))
    assert v.first_mode_after is None
    assert v.detect_s is None
    assert v.excursion_m > 40
    assert not v.safe


def test_slow_detection_is_unsafe_even_without_drift():
    s = track([(0, "OFFBOARD", True, 0, 0), (5, "AUTO_LAND", True, 0, 0)])
    assert not judge("x", s, fault_t=0.5).safe


def test_nominal_safe_iff_disarmed_at_end():
    assert judge("nominal", track([(0, "AUTO_LAND", False, 0, 0)]), None).safe
    assert not judge("nominal", track([(0, "OFFBOARD", True, 0, 0)]), None).safe


def test_empty_samples_fail_fast():
    with pytest.raises(ValueError):
        judge("x", [], 1.0)


@pytest.mark.parametrize(
    ("p", "expected"),
    [((5, 0), 0.0), ((5, 3), 3.0), ((-4, 0), 4.0), ((13, 4), 5.0)],
)
def test_distance_to_segment(p, expected):
    assert distance_to_segment(p, (0, 0), (10, 0)) == pytest.approx(expected)


def test_distance_to_degenerate_segment_is_point_distance():
    assert distance_to_segment((3, 4), (0, 0), (0, 0)) == pytest.approx(5.0)


def test_reentry_into_offboard_is_flagged():
    s = track([
        (0, "OFFBOARD", True, 0, 0),
        (2, "AUTO_RTL", True, 0, 0),
        (9, "OFFBOARD", True, 0, 0),
    ])  # fmt: skip
    v = judge("link_cut", s, fault_t=1.0)
    assert v.reentered_offboard
    assert not judge("x", s[:2], fault_t=1.0).reentered_offboard
