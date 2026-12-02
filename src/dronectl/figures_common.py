"""Shared look for the article figures: tokens, fonts, saving, small drawing helpers."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from dronectl.report import MODE_COLOR as REPORT_MODE_COLOR  # noqa: E402
from dronectl.report import OTHER as REPORT_OTHER  # noqa: E402
from dronectl.report import Row  # noqa: E402

INK, INK2, GRID, FAULT, WHITE = "#15212C", "#5B6B78", "#D9E1E6", "#C2312F", "#FFFFFF"
# one source of truth for mode colours: the results page's palette
MODE_COLOR, OTHER = REPORT_MODE_COLOR, REPORT_OTHER
MODE_NAME = {"OFFBOARD": "Offboard", "AUTO_LOITER": "Hold", "AUTO_RTL": "Return",
             "AUTO_LAND": "Land", "DESCEND": "Land", "AUTO_TAKEOFF": "Takeoff"}  # fmt: skip
WIDTH_IN, DPI = 6.8, 200


def style() -> None:
    plt.rcParams.update({
        "font.family": ["IBM Plex Sans", "Noto Sans CJK JP"],
        "font.size": 8.5, "text.color": INK, "axes.labelcolor": INK2,
        "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": GRID,
        "axes.linewidth": 0.8, "figure.facecolor": WHITE, "axes.facecolor": WHITE,
        "savefig.facecolor": WHITE, "axes.spines.top": False, "axes.spines.right": False,
        "font.weight": 400,
    })  # fmt: skip


def save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)
    return path


def box(ax, x, y, w, h, *, fc=WHITE, ec=INK, lw=1.2, ls="-", r=1.2, z=2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=z))  # fmt: skip


def arrow(ax, p0, p1, *, color=INK, lw=1.4, ls="-", style="-|>", z=3, rad=0.0):
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle=style, mutation_scale=9, color=color,
                                 lw=lw, ls=ls, zorder=z, shrinkA=0, shrinkB=0,
                                 connectionstyle=f"arc3,rad={rad}"))  # fmt: skip


def label(ax, x, y, s, *, size=8.5, color=INK, weight=400, ha="center", va="center", **kw):
    return ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, **kw)


def mode_segments(r: Row, lo: float, hi: float) -> list[tuple[float, float, str]]:
    """(start, end, mode) in seconds relative to the fault, clipped to [lo, hi].

    The strip ends at disarm (mode_at semantics): nothing is drawn once landed."""
    f = r.fault_s
    end = r.disarm_after_fault_s()
    stop = hi if end is None else min(hi, end)
    cuts = sorted({lo, stop, *(t - f for t, _ in r.facts.modes if lo < t - f < stop)})
    out = []
    for a, b in zip(cuts, cuts[1:], strict=False):
        mode = r.mode_at(f + (a + b) / 2)
        if out and out[-1][2] == mode:
            out[-1] = (out[-1][0], b, mode)
        else:
            out.append((a, b, mode))
    return out


def draw_strip(ax, r: Row, y: float, lo: float, hi: float, h: float = 0.34, min_label_s=1.6):
    """Colored bar for one run; mode names written in the bar when it is wide enough."""
    for a, b, mode in mode_segments(r, lo, hi):
        ax.barh(y, b - a, left=a, height=h, color=MODE_COLOR.get(mode, OTHER), lw=0, zorder=3)
        b_vis = min(b, 0) if a < 0 < b else b  # keep the name clear of the fault line
        if b_vis - a >= min_label_s:
            label(ax, (a + b_vis) / 2, y, MODE_NAME.get(mode, mode), size=8, color=WHITE,
                  weight=500, zorder=4)  # fmt: skip


def row_label(ax, y: float, name: str, desc: str) -> None:
    tr = ax.get_yaxis_transform()
    label(ax, -0.015, y + 0.07, name, ha="right", weight=500, transform=tr, va="bottom")
    label(ax, -0.015, y - 0.05, desc, ha="right", size=7.5, color=INK2, transform=tr, va="top")


def fault_line(ax, text: str = "故障注入") -> None:
    ax.axvline(0, color=FAULT, lw=1.6, zorder=5)
    ax.text(-0.15, 1.01, text, color=FAULT, weight=500, ha="right", va="bottom",
            transform=ax.get_xaxis_transform(), fontsize=8.5)  # fmt: skip


def time_axis(ax, lo, hi, ticks, text="故障注入からの時間 (s)") -> None:
    ax.set_xlim(lo, hi)
    ax.set_xticks(ticks)
    ax.set_xlabel(text, fontsize=8.5)
    ax.tick_params(length=3, labelsize=8)
    for s in ("left",):
        ax.spines[s].set_visible(False)
    ax.set_yticks([])
    ax.grid(axis="x", color=GRID, lw=0.6, zorder=0)
    ax.set_axisbelow(True)
