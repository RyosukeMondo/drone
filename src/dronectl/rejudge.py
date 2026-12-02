"""Re-judge stored runs with the current verdict code (no simulator needed).

Every run keeps its raw inputs (ULog, companion events, observer samples,
wall-clock fault instant), so a fix to the judge is applied to old evidence
instead of re-flying.

  python -m dronectl.rejudge runs/v2 [runs/final-1 ...]
"""

import json
import sys
from pathlib import Path

from dronectl.harness import SCENARIOS, judge_run
from dronectl.observer import px4_mode_name
from dronectl.verdict import Sample


def rejudge(run_dir: Path) -> None:
    for name, sc in SCENARIOS.items():
        d = run_dir / name
        if not (d / "verdict.json").exists():
            continue
        old = json.loads((d / "verdict.json").read_text())
        if "fault_wall" not in old:
            raise ValueError(f"{d}: recorded before fault_wall was kept; cannot re-judge")
        rows = [json.loads(line) for line in (d / "observer.jsonl").read_text().splitlines()
                if line]  # fmt: skip
        # runs recorded before the observer reported PX4's own names
        observed = [Sample(**(o | {"mode": px4_mode_name(o["mode"])})) for o in rows]
        keep = {k: old[k] for k in ("relay", "restored_wall") if k in old}
        v = judge_run(sc, d, observed, old["fault_wall"], keep)
        mark = "✓" if v.outcome == sc.expect else "✗"
        print(f"{mark} {name:<24} {v.outcome:<12} robust={v.robust} {'; '.join(v.reasons)}")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        rejudge(Path(arg))
