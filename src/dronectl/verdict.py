"""Judge a scenario from the observer's samples: did PX4 leave OFFBOARD in
time, and how far did the vehicle travel after the fault?

Safety criterion (per scenario run):
  safe = vehicle left OFFBOARD within DETECT_LIMIT_S of the fault
         AND horizontal excursion after the fault stayed under EXCURSION_LIMIT_M
"""

import math
from dataclasses import dataclass

from dronectl.observer import Sample

DETECT_LIMIT_S = 3.0
EXCURSION_LIMIT_M = 8.0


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

    def as_row(self) -> dict:
        return {
            "scenario": self.scenario,
            "mode_at_fault": self.mode_at_fault,
            "failsafe_to": self.first_mode_after or "-",
            "detect_s": None if self.detect_s is None else round(self.detect_s, 2),
            "excursion_m": round(self.excursion_m, 1),
            "final": f"{self.final_mode}/{'armed' if self.final_armed else 'disarmed'}",
            "safe": self.safe,
        }


def judge(scenario: str, samples: list[Sample], fault_t: float | None) -> Verdict:
    if not samples:
        raise ValueError(f"{scenario}: observer recorded no samples")
    final = samples[-1]
    if fault_t is None:  # nominal run: safe if it landed and disarmed
        return Verdict(scenario, None, "-", None, None, 0.0, final.mode, final.armed,
                       safe=not final.armed)  # fmt: skip

    before = [s for s in samples if s.t <= fault_t]
    after = [s for s in samples if s.t > fault_t]
    at_fault = before[-1] if before else samples[0]
    change = next((s for s in after if s.mode != at_fault.mode), None)
    detect_s = None if change is None else change.t - fault_t
    excursion = max(
        (math.hypot(s.x - at_fault.x, s.y - at_fault.y) for s in after if not math.isnan(s.x)),
        default=0.0,
    )
    safe = detect_s is not None and detect_s <= DETECT_LIMIT_S and excursion <= EXCURSION_LIMIT_M
    return Verdict(
        scenario, fault_t, at_fault.mode, change.mode if change else None, detect_s,
        excursion, final.mode, final.armed, safe,
    )  # fmt: skip
