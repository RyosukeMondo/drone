import math

import pytest

from dronectl.verdict import Sample, distance_to_segment, judge

AIR = -5.0


def dense(t0, t1, mode, x, y, armed=True, z=AIR, step=0.1):
    n = round((t1 - t0) / step)
    return [Sample(t0 + k * step, mode, armed, x, y, z) for k in range(n)]


def hold_then_land(fault=1.0):
    return (dense(0, fault + 0.9, "OFFBOARD", 10, 5)
            + dense(fault + 0.9, fault + 8, "AUTO_LOITER", 10, 5.5)
            + dense(fault + 8, fault + 12, "AUTO_LAND", 10, 5.5, z=-0.1)
            + [Sample(fault + 12, "AUTO_LAND", False, 10, 5.5, 0.0)])  # fmt: skip


def test_hold_then_land_is_safe_and_robust():
    v = judge("process_kill", hold_then_land(), fault_t=1.0, require_landed=True)
    assert v.outcome == "safe", v.reasons
    assert v.first_mode_after == "AUTO_LOITER"
    assert v.detect_s == pytest.approx(0.9, abs=0.11)
    assert v.robust


def test_return_to_launch_is_not_penalised_for_flying_home():
    s = dense(0, 1, "OFFBOARD", 10, 10) + [
        Sample(1 + k / 10, "AUTO_RTL", True, 10 - k / 10, 10 - k / 10, AIR) for k in range(101)
    ]
    v = judge("link_cut", s, fault_t=0.5, home=(0, 0))
    assert v.excursion_m == pytest.approx(0, abs=1e-9)
    assert v.outcome == "safe", v.reasons


def test_frozen_flyaway_is_unsafe_and_reports_it_is_still_flying():
    s = [Sample(k / 10, "OFFBOARD", True, 10, 0.2 * k, AIR) for k in range(300)]
    v = judge("frozen", s, fault_t=5.0, home=(0, 0))
    assert v.outcome == "unsafe"
    assert "PX4 never left OFFBOARD" in v.reasons
    assert v.final_speed_m_s == pytest.approx(2.0, rel=0.05)


# Counterexamples from the adversarial review: each used to pass as "safe".


def test_termination_is_not_a_recovery():
    s = dense(0, 1, "OFFBOARD", 10, 0) + dense(1, 13, "TERMINATION", 10, 0, z=0.0)
    v = judge("x", s, fault_t=0.5)
    assert v.outcome == "unsafe"
    assert any("not a recovery mode" in r for r in v.reasons)
    assert any("ground contact" in r for r in v.reasons)


def test_reentry_into_offboard_is_unsafe():
    s = (dense(0, 1, "OFFBOARD", 0, 0) + dense(1, 9, "AUTO_RTL", 0, 0)
         + dense(9, 13, "OFFBOARD", 0, 0))  # fmt: skip
    v = judge("link_cut", s, fault_t=0.5)
    assert v.reentered_offboard
    assert v.outcome == "unsafe"


def test_missing_positions_are_inconclusive():
    s = dense(0, 1, "OFFBOARD", 10, 0) + dense(1, 13, "AUTO_RTL", math.nan, math.nan)
    assert judge("x", s, fault_t=0.5).outcome == "inconclusive"


def test_truncated_observation_is_inconclusive():
    s = dense(0, 1, "OFFBOARD", 10, 0) + dense(1, 2, "AUTO_RTL", 10, 0)
    assert judge("x", s, fault_t=0.5).outcome == "inconclusive"


def test_fault_outside_offboard_is_inconclusive():
    s = dense(0, 2, "AUTO_TAKEOFF", 0, 0) + dense(2, 14, "AUTO_LOITER", 0, 0)
    assert judge("x", s, fault_t=1.0).outcome == "inconclusive"


def test_required_landing_that_never_happens_is_unsafe():
    s = dense(0, 1, "OFFBOARD", 0, 0) + dense(1, 13, "AUTO_LOITER", 0, 0)
    v = judge("x", s, fault_t=0.5, require_landed=True)
    assert v.outcome == "unsafe"
    assert "did not land and disarm" in v.reasons


def test_verdict_near_the_limit_is_not_robust():
    # East at 2 m/s in OFFBOARD until t=4 s, then hold at y=8 m, home at the
    # origin: excursion = 8 - 2 * t_fault exactly.
    s = ([Sample(k / 100, "OFFBOARD", True, 0, 0.02 * k, AIR) for k in range(400)]
         + dense(4.0, 16.0, "AUTO_LOITER", 0, 8.0, step=0.01))  # fmt: skip
    near = judge("x", s, fault_t=1.52, home=(0, 0))  # 4.96 m safe; 1.47 s gives 5.06 m
    assert near.outcome == "safe"
    assert not near.robust
    clear = judge("x", s, fault_t=2.5, home=(0, 0))
    assert clear.outcome == "safe" and clear.robust


def test_nominal_safe_iff_landed():
    s = dense(0, 5, "OFFBOARD", 0, 0) + [Sample(5, "AUTO_LAND", False, 0, 0, 0.0)]
    assert judge("nominal", s, None).outcome == "safe"
    assert judge("nominal", dense(0, 5, "OFFBOARD", 0, 0), None).outcome == "unsafe"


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


def test_offboard_reported_at_disarm_is_not_reentry():
    # PX4 sets nav_state back to the user-intended mode at the disarm instant.
    s = (dense(0, 1, "OFFBOARD", 0, 0) + dense(1, 12, "AUTO_LAND", 0, 0, z=-0.1)
         + [Sample(12, "OFFBOARD", False, 0, 0, 0.0)])  # fmt: skip
    v = judge("pilot_takeover", s, fault_t=0.5, require_landed=True)
    assert not v.reentered_offboard
    assert v.outcome == "safe", v.reasons


def test_immediate_takeover_stays_robust():
    # PX4 switches 20 ms after the fault; +50 ms would land after the switch.
    s = (dense(0, 1.02, "OFFBOARD", 0, 0, step=0.01) + dense(1.02, 12, "AUTO_LAND", 0, 0, z=-0.1)
         + [Sample(12, "AUTO_LAND", False, 0, 0, 0.0)])  # fmt: skip
    v = judge("pilot_takeover", s, fault_t=1.0, require_landed=True)
    assert v.outcome == "safe" and v.robust


def test_dropout_spanning_the_fault_is_inconclusive():
    # Real case (final-1/process_kill): a 2.4 s logger dropout covered the
    # fault, so the last sample before it put the "position at fault" 3 m
    # from where the vehicle really was, and the corridor was wrong.
    s = (dense(0, 19.7, "OFFBOARD", 0, 0) + dense(21.0, 40, "AUTO_RTL", 0, 0, z=-0.1)
         + [Sample(40, "AUTO_RTL", False, 0, 0, 0.0)])  # fmt: skip
    v = judge("process_kill", s, fault_t=20.7, require_landed=True)
    assert v.outcome == "inconclusive"
    assert any("hole" in r for r in v.reasons)
