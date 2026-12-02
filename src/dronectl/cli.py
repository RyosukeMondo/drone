"""dronectl CLI.

dronectl faults [SCENARIO ...] [--out DIR]   run the fault matrix against SITL
dronectl report RUN_DIR                      ULog analysis + plots for a run
dronectl list                                list scenarios
"""

import argparse
import asyncio
import json
import logging
import sys
import time
from pathlib import Path

from dronectl.harness import SCENARIOS, run_scenario
from dronectl.verdict import Verdict


def render_table(rows: list[tuple[Verdict, bool]]) -> str:
    cols = ["scenario", "failsafe_to", "detect_s", "excursion_m", "final", "safe", "expected"]
    data = []
    for v, expect in rows:
        r = v.as_row()
        ok = r["safe"] == expect
        data.append([
            r["scenario"], r["failsafe_to"], "-" if r["detect_s"] is None else f"{r['detect_s']}",
            f"{r['excursion_m']}", r["final"], "safe" if r["safe"] else "UNSAFE",
            ("✓ " if ok else "✗ ") + ("safe" if expect else "unsafe"),
        ])  # fmt: skip
    widths = [max(len(c), *(len(row[i]) for row in data)) for i, c in enumerate(cols)]

    def rule(left: str, mid: str, right: str) -> str:
        return left + mid.join("─" * (w + 2) for w in widths) + right

    def fmt(cells: list[str]) -> str:
        return "│" + "│".join(f" {c:<{w}} " for c, w in zip(cells, widths, strict=True)) + "│"

    out = [rule("┌", "┬", "┐"), fmt(cols), rule("├", "┼", "┤")]
    out += [fmt(row) for row in data] + [rule("└", "┴", "┘")]
    out.append("✓ = observed safety matches the expectation  ✗ = mismatch")
    return "\n".join(out)


async def run_faults(names: list[str], out: Path) -> int:
    rows = []
    for name in names:
        sc = SCENARIOS[name]
        print(f"── {name}: {sc.summary}", flush=True)
        v = await run_scenario(sc, out / name)
        rows.append((v, sc.expect_safe))
        print(
            f"   safe={v.safe} failsafe_to={v.first_mode_after} detect_s={v.detect_s}", flush=True
        )
    table = render_table(rows)
    print(table)
    (out / "summary.txt").write_text(table + "\n")
    (out / "summary.json").write_text(json.dumps(
        [{**v.as_row(), "expected_safe": e} for v, e in rows], indent=2))  # fmt: skip
    return 0 if all(v.safe == e for v, e in rows) else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dronectl", description=__doc__.splitlines()[0])
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("faults", help="run the fault-injection matrix against SITL")
    f.add_argument("scenarios", nargs="*", default=list(SCENARIOS))
    f.add_argument("--out", type=Path, default=Path("runs") / time.strftime("%Y%m%d-%H%M%S"))
    r = sub.add_parser("report", help="ULog analysis and plots for a run directory")
    r.add_argument("run_dir", type=Path)
    sub.add_parser("list", help="list scenarios")
    args = p.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    if args.cmd == "list":
        for sc in SCENARIOS.values():
            print(f"{sc.name:<16} {sc.summary}")
        return 0
    if args.cmd == "faults":
        unknown = set(args.scenarios) - set(SCENARIOS)
        if unknown:
            p.error(f"unknown scenarios: {sorted(unknown)}")
        return asyncio.run(run_faults(args.scenarios, args.out))
    from dronectl.report import build_report

    build_report(args.run_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
