"""Figure 6: what the hang looks like from the decision loop, MAVSDK and PX4."""

import json
from pathlib import Path

import matplotlib.pyplot as plt

from dronectl.companion import SETPOINT_HZ
from dronectl.figures_common import (
    FAULT,
    GRID,
    INK,
    INK2,
    MODE_COLOR,
    MODE_NAME,
    OTHER,
    WIDTH_IN,
    arrow,
    label,
)  # fmt: skip
from dronectl.harness import SUPERVISOR_TIMEOUT_S
from dronectl.report import Row

LO, HI = -0.5, 2.0
LANES = {2: "判断ループ", 1: "MAVSDK C++スレッド", 0: "PX4 (飛行モード)"}


def _events(run_dir: Path, name: str) -> dict[str, dict]:
    lines = (run_dir / name / "companion.jsonl").read_text().splitlines()
    return {e["event"]: e for e in map(json.loads, filter(None, lines))}


def _ticks(lo: float, hi: float) -> list[float]:
    """Schematic 20 Hz grid; only the instants where it stops are measured."""
    k0, k1 = int(lo * SETPOINT_HZ) - 1, int(hi * SETPOINT_HZ) + 1
    return [(k + 0.5) / SETPOINT_HZ for k in range(k0, k1) if lo <= (k + 0.5) / SETPOINT_HZ < hi]


def _px4_segments(r: Row, hang_rel_fault_s: float) -> list[tuple[float, float, str]]:
    t_hang = r.fault_s + hang_rel_fault_s
    cuts = sorted({LO, HI, *(t - t_hang for t, _ in r.facts.modes if LO < t - t_hang < HI)})
    segs = []
    for a, b in zip(cuts, cuts[1:], strict=False):
        segs.append((a, b, r.facts.mode_at(t_hang + (a + b) / 2)))
    return segs


def _panel(ax, r: Row, ev: dict, title: str, hardened: bool) -> dict[str, float]:
    hang = ev["hang_injected"]["t"]
    rel = hang - r.verdict["fault_wall"]
    trip = ev["watchdog_trip"]["t"] - hang if hardened else None
    ax.set_xlim(LO, HI)
    ax.set_ylim(-0.6, 3.0 if hardened else 2.7)
    ax.axis("off")
    ax.plot([0, 0], [-0.25, 2.7], color=FAULT, lw=1.6, zorder=5)
    label(ax, LO, 2.75 if not hardened else 3.3, title, ha="left", va="bottom", weight=500,
          size=9)  # fmt: skip
    for y, name in LANES.items():
        label(ax, LO - 0.04, y, name, ha="right")
        ax.plot([LO, HI], [y, y], color=GRID, lw=0.6, zorder=1)
    for t in _ticks(LO, 0):
        ax.plot([t, t], [1.8, 2.2], color=INK, lw=1.2, zorder=3)
    for t in _ticks(LO, HI if trip is None else trip):
        ax.plot([t, t], [0.8, 1.2], color=INK, lw=1.2, zorder=3)
    label(ax, -0.04, 2.4, "ハング", color=FAULT, ha="right", weight=500)
    for a, b, m in _px4_segments(r, rel):
        ax.barh(0, b - a, left=a, height=0.4, color=MODE_COLOR.get(m, OTHER), lw=0, zorder=3)
        if b - a > 0.5:
            label(ax, (a + b) / 2, 0, MODE_NAME.get(m, m), color="#FFFFFF", weight=500, size=8)
    leave = next((a for a, _, m in _px4_segments(r, rel) if a > 0 and m != "OFFBOARD"), None)
    return {"trip": trip, "leave": leave}


def _intervals(ax, trip: float, leave: float) -> None:
    y = 2.85
    for a, b, txt in ((0, trip, f"① {trip:.2f} s"), (trip, leave, f"② {leave - trip:.1f} s")):
        arrow(ax, (a, y), (b, y), color=INK, lw=1.2, style="<|-|>")
        label(ax, (a + b) / 2, y + 0.08, txt, va="bottom", weight=500)
    ax.plot([trip, trip], [0.5, y], color=INK2, lw=0.9, ls=(0, (3, 2)), zorder=2)
    label(ax, trip + 0.03, 0.5, "kill", color=INK, weight=500, ha="left")
    ax.plot([leave, leave], [0.2, y], color=INK2, lw=0.9, ls=(0, (3, 2)), zorder=2)
    label(ax, 0.32, 1.5, (f"① ハング → kill (閾値 {SUPERVISOR_TIMEOUT_S:g} s は\n"
           "    最後のハートビートから数える)\n② kill → PX4が離脱"),
          ha="left", size=8, color=INK2, linespacing=1.5)  # fmt: skip


def sequence_frozen(frozen: Row, hard: Row, run_dir: Path) -> plt.Figure:
    fig, (a, b) = plt.subplots(2, 1, figsize=(WIDTH_IN, 4.9), sharex=True,
                                gridspec_kw={"height_ratios": [3.3, 4.3], "hspace": 0.12},
    )  # fmt: skip
    fig.subplots_adjust(left=0.24, right=0.985, top=0.97, bottom=0.12)
    _panel(a, frozen, _events(run_dir, "frozen"),
           "(a) 素朴な実装 (frozen): MAVSDKは古い指令値を送り続け、PX4はOffboardのまま",
           False)  # fmt: skip
    info = _panel(b, hard, _events(run_dir, "frozen_hardened"),
                  "(b) スーパーバイザあり (frozen_hardened)", True)  # fmt: skip
    _intervals(b, info["trip"], info["leave"])
    b.axis("on")
    for s in ("left", "right", "top"):
        b.spines[s].set_visible(False)
    b.set_yticks([])
    b.set_xticks([-0.5, 0, 0.5, 1.0, 1.5, 2.0])
    b.tick_params(length=3, labelsize=8)
    b.set_xlabel("ハングからの時間 (s)  ※目盛りは20 Hzの周期を模式化。止まる時刻だけが実測")
    return fig
