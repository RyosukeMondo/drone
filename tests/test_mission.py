import pytest

from dronectl.mission import SquarePlan


def test_square_closes_on_itself():
    plan = SquarePlan(side_m=10, speed_m_s=2)
    dt = 0.05
    n = e = 0.0
    t = 0.0
    while t < plan.duration_s:
        sp = plan.at(t)
        n += sp.north_m_s * dt
        e += sp.east_m_s * dt
        t += dt
    assert n == pytest.approx(0, abs=0.2)
    assert e == pytest.approx(0, abs=0.2)


def test_first_leg_flies_north_and_stops_after_end():
    plan = SquarePlan()
    assert plan.at(0.1).north_m_s == 2.0
    end = plan.at(plan.duration_s + 1)
    assert (end.north_m_s, end.east_m_s, end.down_m_s) == (0, 0, 0)
