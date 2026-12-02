"""Judge one scenario: did PX4 take over in time, and did the vehicle stay
where a correct failsafe would keep it?

Inputs are samples in one clock (the ULog's), so the verdict is computed
from the autopilot's own record. The live observer produces the same Sample
type and is judged by the same function as a cross-check.

  detect_s     fault -> first flight-mode change away from the mode at fault
  excursion_m  max distance from the segment [position at fault, home]:
               Hold stays near 0, a return-to-launch stays near 0,
               a fly-away grows without bound
  safe         detect_s <= DETECT_LIMIT_S and excursion_m <= EXCURSION_LIMIT_M
  reentered    the vehicle went back to the mode it had at the fault (OFFBOARD)
               after the failsafe: the companion resumed control
"""

import math
from dataclasses import dataclass, replace

DETECT_LIMIT_S = 3.0
EXCURSION_LIMIT_M = 5.0
MAP_UNCERTAINTY_S = 0.05  # wall-clock -> ULog mapping of the fault instant


@dataclass(frozen=True)
class Sample:
    t: float
    mode: str
    armed: bool
    x: float  # north, m
    y: float  # east, m
    z: float  # down, m


@dataclass(frozen=True)
class Verdict:
    scenario: str
    fault_t: float | None
    mode_at_fault: str
    first_mode_after: str | None
    detect_s: float | None
    excursion_m: float
    final_mode: str
    final_armed: bool
    safe: bool
    reentered_offboard: bool = False
    final_speed_m_s: float = 0.0  # horizontal; > 0.5 at the end means still flying away
    robust: bool = True  # same safe/unsafe call with the fault shifted by +-MAP_UNCERTAINTY_S

    def as_row(self) -> dict:
        return {
            "scenario": self.scenario,
            "mode_at_fault": self.mode_at_fault,
            "failsafe_to": self.first_mode_after or "-",
            "detect_s": None if self.detect_s is None else round(self.detect_s, 2),
            "excursion_m": round(self.excursion_m, 1),
            "final": f"{self.final_mode}/{'armed' if self.final_armed else 'disarmed'}",
            "safe": self.safe,
            "robust": self.robust,
            "reentry": self.reentered_offboard,
            "final_speed_m_s": round(self.final_speed_m_s, 1),
        }


def distance_to_segment(p: tuple[float, float], a: tuple[float, float],
                        b: tuple[float, float]) -> float:  # fmt: skip
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    seg2 = dx * dx + dy * dy
    u = 0.0 if seg2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / seg2))
    return math.hypot(p[0] - (ax + u * dx), p[1] - (ay + u * dy))


def final_speed(samples: list[Sample], window_s: float = 0.5) -> float:
    last = samples[-1]
    prior = next((s for s in reversed(samples) if last.t - s.t >= window_s), None)
    if prior is None:
        return 0.0
    return math.hypot(last.x - prior.x, last.y - prior.y) / (last.t - prior.t)


def judge(scenario: str, samples: list[Sample], fault_t: float | None,
          home: tuple[float, float] = (0.0, 0.0)) -> Verdict:  # fmt: skip
    """Judge at fault_t, then again with the fault moved by the mapping
    uncertainty: a call that flips inside that window is not robust."""
    v = _judge_at(scenario, samples, fault_t, home)
    if fault_t is None:
        return v
    shifted = [_judge_at(scenario, samples, fault_t + d, home).safe
               for d in (-MAP_UNCERTAINTY_S, MAP_UNCERTAINTY_S)]  # fmt: skip
    return replace(v, robust=all(s == v.safe for s in shifted))


def _judge_at(scenario: str, samples: list[Sample], fault_t: float | None,
              home: tuple[float, float]) -> Verdict:  # fmt: skip
    if not samples:
        raise ValueError(f"{scenario}: no samples to judge")
    final = samples[-1]
    if fault_t is None:  # reference flight: safe if it landed and disarmed
        return Verdict(scenario, None, "-", None, None, 0.0, final.mode, final.armed,
                       safe=not final.armed, final_speed_m_s=final_speed(samples))  # fmt: skip

    before = [s for s in samples if s.t <= fault_t]
    after = [s for s in samples if s.t > fault_t]
    at_fault = before[-1] if before else samples[0]
    change = next((s for s in after if s.mode != at_fault.mode), None)
    detect_s = None if change is None else change.t - fault_t
    origin = (at_fault.x, at_fault.y)
    excursion = max(
        (distance_to_segment((s.x, s.y), origin, home) for s in after if not math.isnan(s.x)),
        default=0.0,
    )
    safe = detect_s is not None and detect_s <= DETECT_LIMIT_S and excursion <= EXCURSION_LIMIT_M
    reentry = change is not None and any(s.mode == at_fault.mode for s in after if s.t > change.t)
    return Verdict(
        scenario, fault_t, at_fault.mode, change.mode if change else None, detect_s,
        excursion, final.mode, final.armed, safe, reentry, final_speed(samples),
    )  # fmt: skip
