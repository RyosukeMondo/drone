"""Repeatability across several runs of the same matrix.

A single run proves a behaviour happened once; the page claims it happens
every time, so it reports the spread of each metric and whether every run
met the scenario's expectation.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from dronectl.harness import SCENARIOS


@dataclass(frozen=True)
class Spread:
    scenario: str
    runs: int
    met: int  # runs meeting the scenario's expectation
    detect_s: tuple[float, float] | None  # (min, max)
    drift_m: tuple[float, float] | None


def _range(values: list[float]) -> tuple[float, float] | None:
    return (min(values), max(values)) if values else None


def spread(run_dirs: list[Path]) -> list[Spread]:
    out = []
    for name, sc in SCENARIOS.items():
        verdicts = [json.loads((d / name / "verdict.json").read_text())
                    for d in run_dirs if (d / name / "verdict.json").exists()]  # fmt: skip
        if not verdicts:
            continue
        met = sum(
            v["safe"] == sc.expect_safe and v.get("reentered_offboard", False) == sc.expect_reentry
            for v in verdicts
        )
        faulted = [v for v in verdicts if v["fault_t"] is not None]
        out.append(Spread(
            name, len(verdicts), met,
            _range([v["detect_s"] for v in faulted if v["detect_s"] is not None]),
            _range([v["excursion_m"] for v in faulted]),
        ))  # fmt: skip
    return out
