"""Render a synchronized replay of every scenario's top-view track as MP4.

All panels share one clock: t = 0 is the fault instant in each flight, so
the viewer sees the failsafes (or their absence) side by side. Uses the same
mode colors as the results page.
"""

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FFMpegWriter  # noqa: E402

from dronectl.report import MODE_COLOR, MODE_LABEL, OTHER, Row, load_rows  # noqa: E402

PAPER, INK, INK_SOFT, GRID, FAULT = "#F6F8F9", "#15212C", "#4A5966", "#D9E1E6", "#C2312F"


def _xy(r: Row, t_rel: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    tr = r.facts.track
    t_fault = r.fault_s if r.fault_s is not None else (r.facts.offboard_entered_s or 0) + 7.0
    t_abs_start = r.facts.offboard_entered_s or 0
    sel = (tr.t >= t_abs_start) & (tr.t <= t_fault + t_rel) & ~np.isnan(tr.x)
    return tr.t[sel], tr.x[sel], tr.y[sel]


def render_video(
    run_dir: Path,
    out: Path,
    before_s: float = 6.0,
    after_s: float = 24.0,
    speed: float = 2.0,
    fps: int = 30,
) -> Path:
    rows = load_rows(run_dir)
    n = len(rows)
    cols = 3 if n <= 6 else min(5, math.ceil(n / 2))
    grid_rows = math.ceil(n / cols)
    col_w, row_h = 0.92 / cols, 0.80 / grid_rows  # panels live in y 0.07..0.87
    plt.rcParams.update({"font.family": "IBM Plex Sans", "font.size": 13})
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor=PAPER)
    fig.text(0.04, 0.94, "When the companion computer fails", fontsize=30, weight=600, color=INK)
    fig.text(
        0.04,
        0.905,
        "PX4 v1.17 SITL + Gazebo Harmonic, read back from each flight's ULog. "
        "All panels aligned at the fault.",
        fontsize=15,
        color=INK_SOFT,
    )
    legend = [
        ("Offboard: companion in control", MODE_COLOR["OFFBOARD"]),
        ("Hold: PX4 failsafe", MODE_COLOR["AUTO_LOITER"]),
        ("Return to launch: PX4 failsafe", MODE_COLOR["AUTO_RTL"]),
        ("Land", MODE_COLOR["AUTO_LAND"]),
        ("x  fault injected", FAULT),
    ]
    x = 0.04
    renderer = fig.canvas.get_renderer()
    for label, color in legend:
        text = "— " + label if not label.startswith("x") else label
        t = fig.text(x, 0.012, text, color=color, fontsize=13, weight=500)
        x += t.get_window_extent(renderer).width / fig.bbox.width + 0.025  # measured, not guessed
    clock = fig.text(0.96, 0.94, "", fontsize=26, ha="right", color=INK, weight=500)
    axes, artists = [], []
    for k, r in enumerate(rows):
        c, rr = k % cols, k // cols
        ax = fig.add_axes([0.04 + c * col_w, 0.07 + (grid_rows - 1 - rr) * row_h,
                           col_w * 0.86, row_h * 0.84])  # fmt: skip
        ax.set_xlim(-7, 17)
        ax.set_ylim(-7, 17)
        ax.set_aspect("equal")
        ax.set_facecolor("white")
        ax.set_xticks(range(-5, 20, 5))
        ax.set_yticks(range(-5, 20, 5))
        ax.tick_params(colors=INK_SOFT, labelsize=9, length=0)
        ax.grid(color=GRID, lw=0.6)
        for s in ax.spines.values():
            s.set_color(GRID if r.safe else FAULT)
        ax.plot([0, 0, 10, 10, 0], [0, 10, 10, 0, 0], ls=(0, (3, 3)), color=INK, alpha=0.4, lw=1)
        ax.set_title(r.name, loc="left", fontsize=15, weight=600, color=INK)
        mode_txt = ax.text(0.02, 0.03, "", transform=ax.transAxes, fontsize=12, weight=500)
        axes.append(ax)
        artists.append((r, ax, mode_txt))
    nframes = int((before_s + after_s) / speed * fps)

    x264 = ["-pix_fmt", "yuv420p", "-crf", "20"]
    writer = FFMpegWriter(fps=fps, codec="libx264", extra_args=x264)
    out.parent.mkdir(parents=True, exist_ok=True)
    with writer.saving(fig, str(out), dpi=100):
        for i in range(nframes + fps):  # hold the last frame ~1 s
            t_rel = -before_s + min(i, nframes) * speed / fps
            clock.set_text(f"t = {t_rel:+.1f} s")
            for r, ax, mode_txt in artists:
                for line in ax.lines[1:]:
                    line.remove()
                for coll in list(ax.collections):
                    coll.remove()
                ts, xs, ys = _xy(r, t_rel)
                if ts.size:
                    modes = [r.mode_at(t) for t in ts]
                    start = 0
                    for j in range(1, len(ts) + 1):
                        if j == len(ts) or modes[j] != modes[start]:
                            e = min(j + 1, len(ts))
                            # top view: east right, north up
                            ax.plot(
                                ys[start:e],
                                xs[start:e],
                                lw=2.6,
                                color=MODE_COLOR.get(modes[start], OTHER),
                            )
                            start = j
                    ax.plot(ys[-1], xs[-1], "o", ms=8, color=INK)
                    mode = modes[-1]
                    mode_txt.set_text(MODE_LABEL.get(mode, mode))
                    mode_txt.set_color(MODE_COLOR.get(mode, OTHER))
                if r.fault_s is not None and t_rel >= 0:
                    tr = r.facts.track
                    k0 = int(np.searchsorted(tr.t, r.fault_s))
                    ax.plot(tr.y[k0], tr.x[k0], "x", ms=13, mew=3, color=FAULT)
                    if not (-7 <= ys[-1] <= 17 and -7 <= xs[-1] <= 17):
                        d = math.hypot(xs[-1] - 5, ys[-1] - 5)
                        mode_txt.set_text(f"{MODE_LABEL.get(mode, mode)}: {d:.0f} m out")
            writer.grab_frame(facecolor=PAPER)
    plt.close(fig)
    return out
