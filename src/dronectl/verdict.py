"""Judge one scenario from samples in one clock (the ULog's).

Outcome is one of:
  inconclusive  the data cannot support a call: the vehicle was not in
                OFFBOARD at the fault, too little was observed after it, or
                too many positions are missing,
                or the log has a hole (dropout) around or after the fault
  safe          every safety check passed (below)
  unsafe        at least one failed; `reasons` names each

Safety checks after a fault:
  detect     PX4 left the fault-time mode within DETECT_LIMIT_S
  recovery   ...into a recovery mode (Hold, Return, Land, Descend), not
             e.g. TERMINATION
  no re-entry  it never went back to OFFBOARD (the failed companion
             regaining control)
  corridor   it stayed within EXCURSION_LIMIT_M of the segment
             [position at fault, home]: holding and returning home pass,
             flying on does not
  no ground contact outside a landing mode while armed
  landed     it ended landed and disarmed (when the run asks for it)

A call that changes when the fault instant moves by MAP_UNCERTAINTY_S (the
wall-clock -> ULog mapping) is reported as not robust.
"""

import math
from dataclasses import dataclass, replace

DETECT_LIMIT_S = 3.0
EXCURSION_LIMIT_M = 5.0
MAP_UNCERTAINTY_S = 0.05
MIN_COVERAGE_S = 10.0
MAX_NAN_FRACTION = 0.1
MAX_GAP_S = 0.5  # longest hole in the track the judge accepts (logger dropout)
GROUND_Z_M = -0.3  # NED: z above this (closer to 0) = within 0.3 m of takeoff height
RECOVERY_MODES = {"AUTO_LOITER", "AUTO_RTL", "AUTO_LAND", "DESCEND"}
LANDING_MODES = {"AUTO_RTL", "AUTO_LAND", "DESCEND"}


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
    outcome: str  # safe | unsafe | inconclusive
    reasons: tuple[str, ...]
    fault_t: float | None
    mode_at_fault: str
    first_mode_after: str | None
    detect_s: float | None
    excursion_m: float
    final_mode: str
    final_armed: bool
    reentered_offboard: bool = False
    final_speed_m_s: float = 0.0
    robust: bool = True
    observed_after_s: float = 0.0

    @property
    def safe(self) -> bool:
        return self.outcome == "safe"

    def as_row(self) -> dict:
        return {
            "scenario": self.scenario,
            "outcome": self.outcome,
            "robust": self.robust,
            "failsafe_to": self.first_mode_after or "-",
            "detect_s": None if self.detect_s is None else round(self.detect_s, 2),
            "excursion_m": round(self.excursion_m, 1),
            "reentry": self.reentered_offboard,
            "final": f"{self.final_mode}/{'armed' if self.final_armed else 'disarmed'}",
            "final_speed_m_s": round(self.final_speed_m_s, 1),
            "reasons": list(self.reasons),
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


def _largest_gap(samples: list[Sample]) -> tuple[float, float]:
    """Longest interval between consecutive samples, and where it starts."""
    gaps = [(b.t - a.t, a.t) for a, b in zip(samples, samples[1:], strict=False)]
    return max(gaps, default=(0.0, 0.0))


def _ground_contact(samples: list[Sample]) -> bool:
    return any(s.armed and s.z > GROUND_Z_M and s.mode not in LANDING_MODES for s in samples)


def judge(scenario: str, samples: list[Sample], fault_t: float | None,
          home: tuple[float, float] = (0.0, 0.0), require_landed: bool = False,
          min_coverage_s: float = MIN_COVERAGE_S) -> Verdict:  # fmt: skip
    if not samples:
        raise ValueError(f"{scenario}: no samples to judge")
    v = _judge_at(scenario, samples, fault_t, home, require_landed, min_coverage_s)
    if fault_t is None or v.outcome == "inconclusive":
        return v
    shifted = [
        _judge_at(scenario, samples, fault_t + d, home, require_landed, min_coverage_s).outcome
        for d in (-MAP_UNCERTAINTY_S, MAP_UNCERTAINTY_S)
    ]
    # A shift that leaves the precondition (e.g. lands after an immediate mode
    # change) is not a flip; only safe <-> unsafe counts.
    return replace(v, robust=all(o in (v.outcome, "inconclusive") for o in shifted))


def _judge_at(scenario, samples, fault_t, home, require_landed, min_coverage_s) -> Verdict:
    final = samples[-1]
    speed = final_speed(samples)
    if fault_t is None:  # reference flight
        reasons = []
        if final.armed:
            reasons.append("did not land and disarm")
        first_air = next((i for i, s in enumerate(samples) if s.z < GROUND_Z_M), None)
        if first_air is not None and _ground_contact(samples[first_air:]):
            reasons.append("ground contact outside a landing mode")
        return Verdict(scenario, "unsafe" if reasons else "safe", tuple(reasons), None, "-",
                       None, None, 0.0, final.mode, final.armed, final_speed_m_s=speed)  # fmt: skip

    before = [s for s in samples if s.t <= fault_t]
    after = [s for s in samples if s.t > fault_t]
    at_fault = before[-1] if before else samples[0]
    observed = (after[-1].t - fault_t) if after else 0.0
    change = next((s for s in after if s.mode != at_fault.mode), None)
    detect_s = None if change is None else change.t - fault_t
    valid_after = [s for s in after if not (math.isnan(s.x) or math.isnan(s.y))]
    origin = (at_fault.x, at_fault.y)
    excursion = max(
        (distance_to_segment((s.x, s.y), origin, home) for s in valid_after), default=0.0
    )
    # Only while armed: on disarm PX4 reports the user-intended mode (OFFBOARD)
    # again, which is bookkeeping, not anyone regaining control.
    reentry = change is not None and any(
        s.mode == at_fault.mode and s.armed for s in after if s.t > change.t
    )

    def verdict(outcome: str, reasons: list[str]) -> Verdict:
        return Verdict(
            scenario, outcome, tuple(reasons), fault_t, at_fault.mode,
            change.mode if change else None, detect_s, excursion, final.mode, final.armed,
            reentry, speed, True, observed,
        )  # fmt: skip

    invalid = []
    if at_fault.mode != "OFFBOARD":
        invalid.append(f"mode at fault was {at_fault.mode}, not OFFBOARD")
    if observed < min_coverage_s:
        invalid.append(f"only {observed:.1f} s observed after the fault")
    if after and 1 - len(valid_after) / len(after) > MAX_NAN_FRACTION:
        invalid.append("too many missing positions after the fault")
    gap, gap_t = _largest_gap([at_fault, *after])
    if gap > MAX_GAP_S:
        invalid.append(f"log has a {gap:.2f} s hole at {gap_t:.1f} s (logger dropout)")
    if invalid:
        return verdict("inconclusive", invalid)

    reasons = []
    if detect_s is None:
        reasons.append("PX4 never left OFFBOARD")
    elif detect_s > DETECT_LIMIT_S:
        reasons.append(f"left OFFBOARD after {detect_s:.1f} s (limit {DETECT_LIMIT_S:g} s)")
    if change is not None and change.mode not in RECOVERY_MODES:
        reasons.append(f"switched to {change.mode}, not a recovery mode")
    if reentry:
        reasons.append("went back to OFFBOARD: the failed companion regained control")
    if excursion > EXCURSION_LIMIT_M:
        reasons.append(f"strayed {excursion:.1f} m from the fault-to-home corridor")
    if _ground_contact(after):
        reasons.append("ground contact outside a landing mode")
    if require_landed and final.armed:
        reasons.append("did not land and disarm")
    return verdict("unsafe" if reasons else "safe", reasons)
