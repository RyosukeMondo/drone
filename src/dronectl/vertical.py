"""A 9:16 short (1080x1920, ~20 s) of two faults, drawn from the ULogs.

The same data as the results page and replay.mp4, cut for a phone feed:
result first (the frozen companion drifting away), then the two cases side by
side in time — the companion killed (PX4 leaves OFFBOARD and returns) and the
companion frozen (PX4 never notices) — then the fix over the Gazebo re-render.

Every number on screen is read from the run's verdict.json, so the clip cannot
drift from the results. Text stays out of TikTok's UI: nothing below 30 % of
the height (caption) or in the right 13 % (buttons).

    uv run python -m dronectl.vertical runs/final-1 out.mp4 [--still 0.6 cover.png]
"""

import argparse
import math
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FFMpegWriter  # noqa: E402
from PIL import Image  # noqa: E402

from dronectl.report import MODE_COLOR, OTHER, Row, load_rows  # noqa: E402

PAPER, INK, SOFT, GRID, FAULT, AMBER, GREEN = (
    "#F6F8F9",
    "#15212C",
    "#4A5966",
    "#D9E1E6",
    "#C2312F",
    "#B7800B",
    "#2E8A57",
)
FONT = ["IBM Plex Sans", "Noto Sans CJK JP"]
W, H, FPS = 10.8, 19.2, 30
# figure fractions (y from the bottom): text band, map, ULog band
TEXT_Y = (0.86, 0.79)
MAP = [0.07, 0.33, 0.76, 0.40]
BAND = [0.07, 0.275, 0.76, 0.035]


@dataclass
class Shot:
    """One cut: a scenario replayed over [t0, t1] seconds relative to the fault."""

    start: float  # clip seconds
    end: float
    kind: str  # "track" | "still"
    scenario: str = ""
    t0: float = 0.0
    t1: float = 0.0
    lines: tuple = ()  # (clip-seconds-from, text, size, color)
    sub: str = ""


def plan(rows: dict[str, Row]) -> list[Shot]:
    kill, frozen = rows["process_kill"].verdict, rows["frozen"].verdict
    detect = kill["detect_s"]
    drift = frozen["excursion_m"]
    seen = frozen["observed_after_s"]
    return [
        Shot(
            0.0,
            1.4,
            "track",
            "frozen",
            8.0,
            seen,
            ((0.0, "判断が止まったまま、", 58, INK), (0.0, "飛び続ける", 74, FAULT)),
        ),
        Shot(
            1.4,
            4.0,
            "track",
            "frozen",
            -7.0,
            0.0,
            ((1.4, "ドローンの頭脳を", 64, INK), (1.4, "飛行中に壊してみた", 64, INK)),
            "PX4 v1.17 SITL・10通りの故障×各3回",
        ),
        Shot(
            4.0,
            10.0,
            "track",
            "process_kill",
            -1.0,
            6.0,
            (
                (4.0, "頭脳のプロセスを止めると", 54, INK),
                (6.2, f"{detect:.1f}秒でPX4が帰還へ", 64, GREEN),
            ),
            "ULogのモード遷移：Offboard → Return",
        ),
        Shot(
            10.0,
            17.0,
            "track",
            "frozen",
            -1.0,
            seen,
            (
                (10.0, "判断ループが固まると", 54, INK),
                (12.0, "PX4は気づかない", 64, FAULT),
                (15.2, f"{math.floor(drift)} m以上流れて、まだ飛行中", 50, FAULT),
            ),
            "古い速度指令が送られ続ける：Offboardのまま",
        ),
        Shot(
            17.0,
            20.0,
            "still",
            "frozen",
            lines=((17.0, "対策：固まったら", 60, INK), (17.0, "黙らせる", 74, GREEN)),
            sub="見張りが止める→PX4が帰還・実機は未検証",
        ),
    ]


def _track(r: Row, t_rel: float):
    tr = r.facts.track
    start = r.facts.offboard_entered_s or 0
    sel = (tr.t >= start) & (tr.t <= r.fault_s + t_rel) & ~np.isnan(tr.x)
    return tr.t[sel], tr.x[sel], tr.y[sel]


def _map_limits(r: Row, t_rel: float):
    """Square view that starts on the 10 m plan and widens to follow a fly-away."""
    _, xs, ys = _track(r, t_rel)
    lo, hi = -6.0, 16.0
    if ys.size:
        hi = max(hi, float(ys.max()) + 6)
    span = hi - lo
    return (lo, hi), (5 - span / 2, 5 + span / 2)


def draw_track(ax, band, r: Row, t_rel: float):
    ax.clear()
    band.clear()
    (x0, x1), (y0, y1) = _map_limits(r, t_rel)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_facecolor("white")
    step = 5 if x1 - x0 < 40 else 10
    ax.set_xticks(np.arange(math.ceil(x0 / step) * step, x1, step))
    ax.set_yticks(np.arange(math.ceil(y0 / step) * step, y1, step))
    ax.tick_params(colors=SOFT, labelsize=15, length=0)
    ax.grid(color=GRID, lw=0.8)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.plot([0, 0, 10, 10, 0], [0, 10, 10, 0, 0], ls=(0, (4, 4)), color=INK, alpha=0.35, lw=1.4)
    ts, xs, ys = _track(r, t_rel)
    if ts.size:
        modes = [r.mode_at(t) for t in ts]
        s = 0
        for j in range(1, len(ts) + 1):
            if j == len(ts) or modes[j] != modes[s]:
                e = min(j + 1, len(ts))
                ax.plot(
                    ys[s:e],
                    xs[s:e],
                    lw=4.5,
                    color=MODE_COLOR.get(modes[s], OTHER),
                    solid_capstyle="butt",
                )
                s = j
        ax.plot(ys[-1], xs[-1], "o", ms=16, color=INK)
    if t_rel >= 0:
        tr = r.facts.track
        k = int(np.searchsorted(tr.t, r.fault_s))
        ax.plot(tr.y[k], tr.x[k], "x", ms=24, mew=5, color=FAULT)
    ax.text(
        0.02,
        0.02,
        "上から見た飛行経路（m）",
        transform=ax.transAxes,
        fontsize=16,
        color=SOFT,
        family=FONT,
    )

    # ULog mode band: what PX4 itself logged, aligned at the fault
    lo, hi = -2.0, max(8.0, t_rel)
    band.set_xlim(lo, hi)
    band.set_ylim(0, 1)
    band.axis("off")
    grid = np.linspace(lo, min(t_rel, hi), 400)
    if grid.size > 1:
        ms = [r.mode_at(r.fault_s + g) for g in grid]
        s = 0
        for j in range(1, len(grid) + 1):
            if j == len(grid) or ms[j] != ms[s]:
                band.axvspan(
                    grid[s],
                    grid[min(j, len(grid) - 1)],
                    0.15,
                    0.85,
                    color=MODE_COLOR.get(ms[s], OTHER),
                    alpha=0.85,
                    lw=0,
                )
                s = j
    band.axvline(0, color=FAULT, lw=3) if t_rel >= 0 else None
    d = r.verdict.get("detect_s")
    if d is not None and t_rel >= d:
        band.axvline(d, 0.85, 1.25, color=AMBER, lw=5, clip_on=False)
    band.text(lo, -0.55, "ULog：飛行モード", fontsize=16, color=SOFT, family=FONT, va="top")


def draw_still(ax, band, img: np.ndarray, u: float):
    """Slow push-in on the Gazebo re-render (u in 0..1)."""
    ax.clear()
    band.clear()
    band.axis("off")
    ax.axis("off")
    # crop to the flight (the re-render's right half is empty grid), then push in
    crop = img[0:766, 150:950]
    h, w = crop.shape[:2]
    z = 1.0 + 0.15 * u
    cw, ch = w / z, h / z
    cx, cy = w * 0.42, h * 0.55
    x0, y0 = int(max(0, cx - cw / 2)), int(max(0, cy - ch / 2))
    ax.imshow(crop[y0 : y0 + int(ch), x0 : x0 + int(cw)])
    ax.text(
        0.02,
        0.02,
        "Gazeboで再描画（ULogの位置・姿勢から）",
        transform=ax.transAxes,
        fontsize=16,
        color=SOFT,
        family=FONT,
    )


def render(run_dir: Path, still: Path, out: Path, cover: tuple[float, Path] | None = None) -> Path:
    rows = {r.name: r for r in load_rows(run_dir)}
    shots = plan(rows)
    img = np.asarray(Image.open(still).convert("RGB"))
    plt.rcParams.update({"font.family": FONT})
    fig = plt.figure(figsize=(W, H), dpi=100, facecolor=PAPER)
    for y in np.arange(0, 1, 32 / 1920):
        fig.add_artist(plt.Line2D([0, 1], [y, y], color=INK, alpha=0.05, lw=1))
    ax = fig.add_axes(MAP)
    band = fig.add_axes(BAND)
    texts = [fig.text(0.07, y, "", fontsize=60, weight=700, color=INK) for y in TEXT_Y]
    texts.append(fig.text(0.07, 0.755, "", fontsize=30, color=SOFT))

    total = shots[-1].end

    def frame(tc: float):
        sh = next(s for s in shots if s.start <= tc < s.end) if tc < total else shots[-1]
        u = (tc - sh.start) / (sh.end - sh.start)
        if sh.kind == "track":
            draw_track(ax, band, rows[sh.scenario], sh.t0 + u * (sh.t1 - sh.t0))
        else:
            draw_still(ax, band, img, u)
        shown = [ln for ln in sh.lines if tc >= ln[0]][-2:]
        for k in range(2):
            if k < len(shown):
                _, txt, size, color = shown[k]
                texts[k].set_text(txt)
                texts[k].set_fontsize(size)
                texts[k].set_color(color)
            else:
                texts[k].set_text("")
        texts[2].set_text(sh.sub)

    if cover:
        frame(cover[0])
        cover[1].parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(cover[1], dpi=100, facecolor=PAPER)
    x264 = ["-pix_fmt", "yuv420p", "-crf", "18"]
    writer = FFMpegWriter(fps=FPS, codec="libx264", extra_args=x264)
    out.parent.mkdir(parents=True, exist_ok=True)
    with writer.saving(fig, str(out), dpi=100):
        for i in range(int(total * FPS)):
            frame(i / FPS)
            writer.grab_frame(facecolor=PAPER)
    plt.close(fig)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("run_dir", type=Path)
    p.add_argument("out", type=Path)
    still = Path("runs/render3d/frozen_3d/wide/wide.png")  # frozen + frozen_hardened, Gazebo
    p.add_argument("--still-image", type=Path, default=still)
    p.add_argument("--cover", nargs=2, metavar=("SECONDS", "PNG"))
    a = p.parse_args()
    cover = (float(a.cover[0]), Path(a.cover[1])) if a.cover else None
    print(render(a.run_dir, a.still_image, a.out, cover))


if __name__ == "__main__":
    main()
