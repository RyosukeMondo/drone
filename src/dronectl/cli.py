"""dronectl CLI.

dronectl faults [SCENARIO ...] [--out DIR]   run the fault matrix against SITL
dronectl report RUN_DIR                      ULog analysis + plots for a run
dronectl figures RUN [--also RUN ...] --out DIR   static PNG figures
dronectl starter-figures --out DIR             starter-article figures
dronectl starter-sns [--post-qiita]           Qiita / X / LinkedIn variants
dronectl render3d RUN --out DIR [--only NAME]     Gazebo re-render of logged flights
dronectl list                                list scenarios
"""

import argparse
import asyncio
import json
import logging
import shutil
import sys
import time
from pathlib import Path

from dronectl.harness import SCENARIOS, Scenario, SetupError, run_scenario
from dronectl.verdict import Verdict


def meets_expectation(v: Verdict, sc: Scenario) -> bool:
    return v.outcome == sc.expect


def outcome_word(v: Verdict) -> str:
    if v.outcome == "safe" and not v.robust:
        return "marginal"
    return v.outcome.upper() if v.outcome != "safe" else "safe"


def render_table(rows: list[tuple[Verdict, Scenario]]) -> str:
    cols = ["scenario", "failsafe_to", "detect_s", "drift_m", "outcome", "expected", "why"]
    data = []
    for v, sc in rows:
        r = v.as_row()
        data.append([
            r["scenario"], r["failsafe_to"], "-" if r["detect_s"] is None else f"{r['detect_s']}",
            f"{r['excursion_m']}", outcome_word(v),
            ("✓ " if meets_expectation(v, sc) else "✗ ") + sc.expect,
            "; ".join(r["reasons"])[:60],
        ])  # fmt: skip
    widths = [max(len(c), *(len(row[i]) for row in data)) for i, c in enumerate(cols)]

    def rule(left: str, mid: str, right: str) -> str:
        return left + mid.join("─" * (w + 2) for w in widths) + right

    def fmt(cells: list[str]) -> str:
        return "│" + "│".join(f" {c:<{w}} " for c, w in zip(cells, widths, strict=True)) + "│"

    out = [rule("┌", "┬", "┐"), fmt(cols), rule("├", "┼", "┤")]
    out += [fmt(row) for row in data] + [rule("└", "┴", "┘")]
    out.append("✓ = outcome matches what a correct system should produce  ✗ = mismatch")
    return "\n".join(out)


SETUP_ATTEMPTS = 3


async def run_faults(names: list[str], out: Path) -> int:
    rows, errors = [], []
    for name in names:
        sc = SCENARIOS[name]
        print(f"── {name}: {sc.summary}", flush=True)
        v = None
        for attempt in range(1, SETUP_ATTEMPTS + 1):
            try:
                v = await run_scenario(sc, out / name)
                break
            except SetupError as e:
                print(f"   setup failed (attempt {attempt}/{SETUP_ATTEMPTS}): {e}", flush=True)
                shutil.move(out / name, out / f"{name}.setup-failed-{attempt}")
        if v is None:
            errors.append(name)
            continue
        rows.append((v, sc))
        print(
            f"   safe={v.safe} failsafe_to={v.first_mode_after} detect_s={v.detect_s}", flush=True
        )
    table = render_table(rows)
    if errors:
        table += f"\nERROR: setup never reached the fault point for: {', '.join(errors)}"
    print(table)
    (out / "summary.txt").write_text(table + "\n")
    (out / "summary.json").write_text(json.dumps(
        [{**v.as_row(), "expected": sc.expect,
          "meets_expectation": meets_expectation(v, sc)} for v, sc in rows], indent=2))  # fmt: skip
    return 0 if not errors and all(meets_expectation(v, sc) for v, sc in rows) else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dronectl", description=__doc__.splitlines()[0])
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("faults", help="run the fault-injection matrix against SITL")
    f.add_argument("scenarios", nargs="*", default=list(SCENARIOS))
    f.add_argument("--out", type=Path, default=Path("runs") / time.strftime("%Y%m%d-%H%M%S"))
    r = sub.add_parser("report", help="ULog analysis and plots for a run directory")
    r.add_argument("run_dir", type=Path)
    r.add_argument("--no-video", action="store_true", help="skip the MP4 replay")
    r.add_argument("--content", type=Path, help="dir of *.tmpl.md posts to fill with numbers")
    r.add_argument(
        "--also",
        type=Path,
        nargs="*",
        default=[],
        help="more run dirs of the same matrix, for the repeatability table",
    )
    g3 = sub.add_parser("render3d", help="Gazebo re-render of logged flights (needs the sim image)")
    g3.add_argument("run_dir", type=Path)
    g3.add_argument("--out", type=Path, required=True)
    g3.add_argument("--work", type=Path, default=Path("runs/render3d"), help="raw frames, worlds")
    g3.add_argument("--only", nargs="*", help="scene names (default: all)")
    g = sub.add_parser("figures", help="static PNG figures for the article")
    g.add_argument("run_dir", type=Path)
    g.add_argument("--also", type=Path, nargs="*", default=[], help="more runs for the matrix")
    g.add_argument("--out", type=Path, required=True)
    gs = sub.add_parser("starter-figures", help="figures for the starter articles")
    gs.add_argument("--facts", type=Path, default=Path("content/ja/starter/facts.toml"))
    gs.add_argument("--out", type=Path, required=True)
    gp = sub.add_parser("starter-sns", help="Qiita / X / LinkedIn variants of the starter articles")
    gp.add_argument("starter", type=Path, nargs="?", default=Path("content/ja/starter"))
    gp.add_argument("--out", type=Path, default=Path("docs/content/ja/starter/sns"))
    gp.add_argument(
        "--post-qiita", action="store_true", help="create/update on Qiita (QIITA_TOKEN)"
    )
    sub.add_parser("list", help="list scenarios")
    args = p.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    if args.cmd == "list":
        for sc in SCENARIOS.values():
            print(f"{sc.name:<18} {sc.summary}")
        return 0
    if args.cmd == "faults":
        unknown = set(args.scenarios) - set(SCENARIOS)
        if unknown:
            p.error(f"unknown scenarios: {sorted(unknown)}")
        return asyncio.run(run_faults(args.scenarios, args.out))
    if args.cmd == "render3d":
        from dronectl.figure3d import build_3d

        for path in build_3d(args.run_dir, args.out, args.work, args.only):
            print(path)
        return 0
    if args.cmd == "starter-figures":
        from dronectl.figures_starter import build_starter

        for path in build_starter(args.facts, args.out):
            print(path)
        return 0
    if args.cmd == "starter-sns":
        from dronectl import starter_publish as sp

        if args.post_qiita:
            print(sp.main_post(args.starter))
        for path in sp.render(args.starter, args.out):
            print(path)
        return 0
    if args.cmd == "figures":
        from dronectl.figures import build_figures

        for path in build_figures([args.run_dir, *args.also], args.out):
            print(path)
        return 0
    from dronectl.report import build_report

    page = build_report(args.run_dir, also=args.also, content=args.content)
    if not args.no_video:
        from dronectl.video import render_video

        print(f"video: {render_video(args.run_dir, page.parent / 'replay.mp4')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
