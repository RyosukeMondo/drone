"""Static 2D figures (PNG) for the article, all numbers read from the run directories.

    dronectl figures RUN [--also RUN ...] --out DIR

The first run supplies the single-run figures (timelines, sequence); the matrix
figure plots every run given.
"""

import json
from pathlib import Path

import matplotlib.pyplot as plt

from dronectl.figures_common import (
    FAULT,
    GRID,
    INK,
    INK2,
    WIDTH_IN,
    arrow,
    label,
    save,
    style,
)  # fmt: skip
from dronectl.figures_diagrams import architecture, failsafe
from dronectl.figures_sequence import sequence_frozen
from dronectl.figures_timeline import timeline_reentry, timeline_silent, timeline_takeover
from dronectl.harness import SCENARIOS
from dronectl.report import load_rows
from dronectl.verdict import EXCURSION_LIMIT_M

EXCURSION_AXIS_M = 8.0
RUN_DY = (-0.16, 0.0, 0.16)  # vertical offsets so repeated runs do not overprint
ROW_NOTE = {"nominal": "故障なし"}
# rows whose mode change was commanded, not a failsafe detecting anything
COMMANDED = {"clean_exit": "自ら Hold を要求", "pilot_takeover": "地上局の指令",
             "pilot_takeover_hardened": "地上局の指令"}  # fmt: skip


def _verdicts(run_dirs: list[Path]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {n: [] for n in SCENARIOS}
    for d in run_dirs:
        for n in SCENARIOS:
            f = d / n / "verdict.json"
            if f.exists():
                out[n].append(json.loads(f.read_text()))
    return out


def _dot(ax, x, y, v):
    ax.plot(x, y, "o", ms=4.6, color=FAULT if v["outcome"] == "unsafe" else INK, mfc="none"
            if v["outcome"] == "unsafe" else INK, mew=1.4, zorder=4)  # fmt: skip


def _detect_panel(ax, vs: dict[str, list[dict]], loss: float, ys: dict[str, float]) -> None:
    ax.set_xlim(-0.05, 2.0)
    ax.axvline(loss, color=INK2, lw=1, ls=(0, (3, 2)), zorder=1)
    label(
        ax,
        loss + 0.03,
        len(ys) - 0.1,
        f"COM_OF_LOSS_T = {loss:g} s",
        ha="left",
        size=7.5,
        color=INK2,
    )
    for n, y in ys.items():
        if not any(v["detect_s"] is not None for v in vs[n]):
            note = ROW_NOTE.get(n, "検知せず")
            label(ax, 0.04, y, note, ha="left", color=FAULT if n != "nominal" else INK2,
                  weight=500)  # fmt: skip
        for k, v in enumerate(vs[n]):
            if v["detect_s"] is not None:
                _dot(ax, v["detect_s"], y + RUN_DY[k % 3], v)
        if n in COMMANDED:
            label(ax, 0.17, y, f"({COMMANDED[n]})", ha="left", size=7.5, color=INK2)
    ax.set_xlabel("Offboard を離れるまで (s)")


def _excursion_panel(ax, vs: dict[str, list[dict]], ys: dict[str, float]) -> None:
    ax.set_xlim(-0.2, EXCURSION_AXIS_M)
    ax.axvline(EXCURSION_LIMIT_M, color=INK2, lw=1, ls=(0, (3, 2)), zorder=1)
    label(ax, EXCURSION_LIMIT_M + 0.1, len(ys) - 0.1, f"上限 {EXCURSION_LIMIT_M:g} m", ha="left",
          size=7.5, color=INK2)  # fmt: skip
    for n, y in ys.items():
        if n in ROW_NOTE:  # no fault, so no fault-to-home corridor to measure against
            label(ax, 0.04, y, "対象外", ha="left", color=INK2, weight=500)
            continue
        ex = [v["excursion_m"] for v in vs[n]]
        if ex and min(ex) > EXCURSION_AXIS_M:
            arrow(ax, (EXCURSION_AXIS_M - 1.6, y), (EXCURSION_AXIS_M - 0.02, y), color=FAULT)
            label(ax, EXCURSION_AXIS_M - 1.7, y, f"≥ {int(min(ex))} m (暴走)", ha="right",
                  color=FAULT, weight=500)  # fmt: skip
            continue
        for k, v in enumerate(vs[n]):
            _dot(ax, v["excursion_m"], y + RUN_DY[k % 3], v)
    ax.set_xlabel("故障位置–ホーム線分からの最大距離 (m)")


def matrix(run_dirs: list[Path]) -> plt.Figure:
    vs = _verdicts(run_dirs)
    names = list(SCENARIOS)
    ys = {n: len(names) - 1 - i for i, n in enumerate(names)}
    fig, (a, b) = plt.subplots(1, 2, figsize=(WIDTH_IN, 4.3), sharey=True,
                               gridspec_kw={"wspace": 0.14, "width_ratios": [1, 1.25]})  # fmt: skip
    fig.subplots_adjust(left=0.3, right=0.985, top=0.97, bottom=0.26)
    loss = next(v for r in load_rows(run_dirs[0]) for v in [r.facts.params["COM_OF_LOSS_T"]])
    _detect_panel(a, vs, loss, ys)
    _excursion_panel(b, vs, ys)
    for ax in (a, b):
        ax.set_ylim(-0.6, len(names) + 0.15)
        ax.grid(axis="y", color=GRID, lw=0.5, zorder=0)
        ax.tick_params(length=3, labelsize=8)
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_axisbelow(True)
    a.set_yticks(list(ys.values()), [""] * len(ys))
    for n, y in ys.items():
        unsafe = SCENARIOS[n].expect == "unsafe"
        label(a, -0.03, y + (0.17 if unsafe else 0), n, ha="right", weight=500,
              color=INK2 if unsafe else INK, transform=a.get_yaxis_transform())  # fmt: skip
        if unsafe:
            label(a, -0.03, y - 0.29, "(危険を再現)", ha="right", size=7.5, color=INK2,
                  transform=a.get_yaxis_transform())  # fmt: skip
    runs = max(map(len, vs.values()))
    key = fig.add_axes((0.55, 0.02, 0.435, 0.06))
    key.set_axis_off()
    key.set_xlim(0, 1)
    key.set_ylim(0, 1)
    _dot(key, 0.03, 0.5, {"outcome": "safe"})
    label(key, 0.06, 0.5, "安全判定", ha="left", size=7.5, color=INK2)
    _dot(key, 0.25, 0.5, {"outcome": "unsafe"})
    label(key, 0.28, 0.5, "危険判定", ha="left", size=7.5, color=INK2)
    label(key, 1.0, 0.5, f"各行 {runs} 回の実行", ha="right", size=7.5, color=INK2)
    return fig


def build_figures(run_dirs: list[Path], out_dir: Path) -> list[Path]:
    style()
    rows = load_rows(run_dirs[0])
    by = {r.name: r for r in rows}
    figs = {
        "architecture": architecture(),
        "failsafe_decision": failsafe(rows[0].facts.params),
        "timeline_silent": timeline_silent(rows),
        "timeline_reentry": timeline_reentry(rows),
        "timeline_takeover": timeline_takeover(rows),
        "sequence_frozen": sequence_frozen(by["frozen"], by["frozen_hardened"], run_dirs[0]),
        "matrix": matrix(run_dirs),
    }
    return [save(f, out_dir / f"{n}.png") for n, f in figs.items()]
