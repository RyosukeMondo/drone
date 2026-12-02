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


def test_verdict_near_the_limit_is_not_robust():
    # Flies east at 2 m/s in OFFBOARD until t=4 s, then holds at y=8 m.
    # With home at the origin, excursion = 8 - 2 * t_fault (exactly).
    s = track([(k / 100, "OFFBOARD", True, 0, 0.02 * k) for k in range(400)]
              + [(4.0 + k / 100, "AUTO_LOITER", True, 0, 8.0) for k in range(100)])  # fmt: skip
    near = judge("x", s, fault_t=1.52, home=(0, 0))  # 4.96 m: safe, but 1.47 s gives 5.06 m
    assert near.safe
    assert near.excursion_m == pytest.approx(4.96, abs=0.02)
    assert not near.robust
    clear = judge("x", s, fault_t=2.5, home=(0, 0))  # 3.0 m either way
    assert clear.safe and clear.robust


def test_final_speed_reports_a_vehicle_still_flying():
    s = track([(t / 10, "OFFBOARD", True, 0, 0.2 * t) for t in range(0, 30)])
    v = judge("frozen", s, fault_t=0.5, home=(0, 0))
    assert v.final_speed_m_s == pytest.approx(2.0, rel=0.05)
