"""Article figures from the Gazebo re-render: a wide view of the logged flight
with lettered markers, close-ups of each vehicle, and captions computed from
the log (never typed).

  dronectl render3d runs/final-1 --out docs/content/ja/img
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from dronectl.render3d import (  # noqa: E402
    FAULT,
    INSET_H,
    INSET_W,
    PLAN,
    WIDE_H,
    WIDE_W,
    Actor,
    Inset,
    Label,
    Scene,
    actor,
    framed,
    render_scene,
)
from dronectl.report import MODE_COLOR, OTHER, Row, load_rows  # noqa: E402
from dronectl.scene3d import LANDED_Z_M  # noqa: E402

INK, INK2, RULE = "#15212C", "#5B6B78", "#D5DDE2"
# every word a figure prints, per language; numbers are filled in from the log
TEXT = {
    "ja": {
        "OFFBOARD": "オフボード (コンパニオンが操縦)", "AUTO_RTL": "Return (帰還)",
        "AUTO_LOITER": "Hold (その場で停止)", "AUTO_LAND": "Land (着陸)",
        "AUTO_TAKEOFF": "Takeoff (離陸)",
        "since": "故障から {since:.0f} s 後: ホームから {d:.0f} m, 高度 {alt:.0f} m",
        "disarmed": "着陸してディスアーム済み", "mode": "モード: {m}",
        "plan": "計画した正方形", "fault": "故障を注入した位置",
        "home": "ホーム", "hang": "ここでハング",
        "naive_frozen": "素朴な実装: 最後の速度指令のまま飛び続ける",
        "hard_frozen": "スーパーバイザあり: {trip:.2f} s 後に kill → 帰還",
        "detect": "{s:.1f} s 後に Return へ", "climb": "高度 {h:.0f} m まで上昇してから帰還",
        "landed_home": "ホームに着陸",
        "back": "リンク復帰 (高度 {h:.0f} m) → オフボードに戻り、計画の続きへ",
        "naive_land": "素朴な実装: ホームから {d:.0f} m に着陸",
        "hard_land": "対策版: Return のままホームから {d:.0f} m に着陸",
    },
    "en": {
        "OFFBOARD": "Offboard (companion in control)", "AUTO_RTL": "Return",
        "AUTO_LOITER": "Hold", "AUTO_LAND": "Land", "AUTO_TAKEOFF": "Takeoff",
        "since": "{since:.0f} s after the fault: {d:.0f} m from home, {alt:.0f} m up",
        "disarmed": "landed and disarmed", "mode": "mode: {m}",
        "plan": "planned square", "fault": "fault injected",
        "home": "home", "hang": "hangs here",
        "naive_frozen": "Naive: flies on at the last velocity",
        "hard_frozen": "Supervised: killed after {trip:.2f} s → Return",
        "detect": "Return after {s:.1f} s", "climb": "climbs to {h:.0f} m, then returns",
        "landed_home": "lands at home",
        "back": "link back at {h:.0f} m → offboard again, resumes the plan",
        "naive_land": "naive: lands {d:.0f} m from home",
        "hard_land": "hardened: stays in Return, lands {d:.0f} m from home",
    },
}  # fmt: skip
LANGS = tuple(TEXT)
MODES = ("OFFBOARD", "AUTO_RTL", "AUTO_LOITER", "AUTO_LAND", "AUTO_TAKEOFF")
GAP, CAPTION_H, LEGEND_H = 24, 150, 100
FS_LABEL, FS_LEGEND, FS_TITLE, FS_CAPTION = 20, 19, 22, 19  # px at 2x: >= 9.5 px at 680


@dataclass
class Panel:
    """What a close-up caption says, read from the log at the actor's end time."""

    title: str
    lines: list[str]


def describe(a: Actor, lang: str = "ja") -> Panel:
    t = TEXT[lang]
    x, y, z = a.position()
    mode = a.row.mode_at(a.t_end)
    since = a.t_end - a.row.fault_s
    alt = max(z - LANDED_Z_M, 0.0)
    lines = [t["since"].format(since=since, d=math.hypot(x, y), alt=alt)]
    if mode == "DISARMED":
        lines.append(t["disarmed"])
    else:
        lines.append(t["mode"].format(m=t.get(mode, mode)))
    return Panel("", lines)


def _font() -> None:
    plt.rcParams.update({"font.family": ["IBM Plex Sans", "Noto Sans CJK JP"],
                         "text.color": INK})  # fmt: skip


def _badge(ax, xy, letter: str, size: float = 15) -> None:
    ax.text(*xy, letter, ha="center", va="center", fontsize=size, weight=600, color="white",
            bbox={"boxstyle": "circle,pad=0.32", "fc": INK, "ec": "white", "lw": 2})  # fmt: skip


def _modes_present(scene: Scene) -> list[str]:
    seen = []
    for a in scene.actors:
        for t, m in a.row.facts.modes:
            if m in MODES and m not in seen and t <= a.t_end:
                seen.append(m)
    return seen


def compose(
    scene: Scene, shots: dict[str, Path], titles: list[str], out: Path, lang: str = "ja"
) -> Path:
    _font()
    n = len(scene.insets)
    height = WIDE_H + LEGEND_H + (GAP + INSET_H + CAPTION_H if n else 0)
    fig = plt.figure(figsize=(WIDE_W / 100, height / 100), dpi=100)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDE_W)
    ax.set_ylim(height, 0)
    ax.set_axis_off()
    ax.imshow(np.asarray(Image.open(shots["wide"])), extent=(0, WIDE_W, WIDE_H, 0))
    ax.add_patch(plt.Rectangle((0.5, 0.5), WIDE_W - 1, WIDE_H - 1, fill=False, ec=RULE, lw=1))
    for lab in scene.labels:
        _label(ax, scene, lab)
    for k, i in enumerate(scene.insets):  # letter beside each vehicle in the wide view
        uv = scene.wide.project(scene.actors[i.actor].position())
        tip = (uv[0] + i.badge[0], uv[1] + i.badge[1])
        ax.plot([uv[0], tip[0]], [uv[1], tip[1]], color=INK, lw=1.5)
        _badge(ax, tip, "AB"[k])
    _legend(ax, _modes_present(scene), WIDE_H + 26, TEXT[lang])
    y0 = WIDE_H + LEGEND_H + GAP
    for k, i in enumerate(scene.insets):
        x0 = k * (INSET_W + (WIDE_W - n * INSET_W) / max(n - 1, 1))
        img = np.asarray(Image.open(shots[f"inset{k}"]))
        ax.imshow(img, extent=(x0, x0 + INSET_W, y0 + INSET_H, y0))
        ax.add_patch(plt.Rectangle((x0 + 0.5, y0 + 0.5), INSET_W - 1, INSET_H - 1,
                                   fill=False, ec=RULE, lw=1))  # fmt: skip
        _badge(ax, (x0 + 30, y0 + 30), "AB"[k])
        panel = describe(scene.actors[i.actor], lang)
        ax.text(x0, y0 + INSET_H + 16, titles[k], va="top", fontsize=FS_TITLE, weight=500)
        ax.text(x0, y0 + INSET_H + 52, "\n".join(panel.lines), va="top", fontsize=FS_CAPTION,
                color=INK2, linespacing=1.5)  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=100, facecolor="white")
    plt.close(fig)
    return out


def _label(ax, scene: Scene, lab: Label) -> None:
    uv = scene.wide.project(lab.anchor)
    if uv is None:
        raise ValueError(f"{scene.name}: label {lab.text!r} anchor is behind the camera")
    at = (uv[0] + lab.offset[0], uv[1] + lab.offset[1])
    ax.annotate(lab.text, xy=uv, xytext=at, fontsize=FS_LABEL, color=INK, ha="center", va="center",
                bbox={"boxstyle": "round,pad=0.4", "fc": "white", "ec": RULE, "lw": 1},
                arrowprops={"arrowstyle": "-", "color": INK2, "lw": 1.2,
                            "shrinkA": 0, "shrinkB": 3})  # fmt: skip


def _legend(ax, modes: list[str], y: float, t: dict[str, str]) -> None:
    """Swatches for the modes drawn, the plan and the fault; wraps to a second row."""
    items = [(MODE_COLOR.get(m, OTHER), "line", t[m]) for m in modes]
    items += [(PLAN, "dash", t["plan"]), (FAULT, "dot", t["fault"])]
    x, row_h = 4, 40
    for color, kind, text in items:
        t = ax.text(x + 44, y, text, va="center", fontsize=FS_LEGEND, color=INK2)
        w = 44 + _text_width(ax, t) + 30
        if x + w > WIDE_W and x > 4:
            t.remove()
            x, y = 4, y + row_h
            t = ax.text(x + 44, y, text, va="center", fontsize=FS_LEGEND, color=INK2)
        if kind == "line":
            ax.plot([x, x + 34], [y, y], color=color, lw=5, solid_capstyle="butt")
        elif kind == "dash":
            ax.plot([x, x + 34], [y, y], color=color, lw=2, ls=(0, (3, 2)))
        else:
            ax.plot([x + 17], [y], "o", color=color, ms=10)
        x += w


def _text_width(ax, t) -> float:
    fig = ax.figure
    bb = t.get_window_extent(fig.canvas.get_renderer())
    return bb.width * (ax.get_xlim()[1] - ax.get_xlim()[0]) / (fig.bbox.width)


# ── the scenes ───────────────────────────────────────────────────────────────


def _rows(run: Path) -> dict[str, Row]:
    return {r.name: r for r in load_rows(run)}


def scene_frozen(run: Path, lang: str = "ja", after_s: float = 18.0) -> tuple[Scene, list[str]]:
    t = TEXT[lang]
    rows = _rows(run)
    a = actor(rows, run, "frozen", "x500_a", rows["frozen"].fault_s + after_s)
    b = actor(rows, run, "frozen_hardened", "x500_b", rows["frozen_hardened"].fault_s + after_s)
    pts = [a.position(), b.position(), (0, 0, 0), (10, 10, 5), (0, 10, 0)]
    fault = a.position(a.row.fault_s)
    sc = Scene("frozen_3d", [a, b], framed(pts, -115, 20), extent=(-10, 60, -10, 25),
               trail_r=0.16, insets=[Inset(0, "", "", azimuth=-70, elevation=12, distance=2.2),
                                     Inset(1, "", "", azimuth=-100, elevation=10,
                                           badge=(-44, 10))],
               labels=[Label(t["home"], (0, 0, 0), (-70, 30)),
                       Label(t["hang"], fault, (-110, -60))])  # fmt: skip
    ev = {e["event"]: e["t"] for e in map(json.loads, filter(None, (
        run / "frozen_hardened" / "companion.jsonl").read_text().splitlines()))}  # fmt: skip
    trip = ev["watchdog_trip"] - ev["hang_injected"]
    return sc, [t["naive_frozen"], t["hard_frozen"].format(trip=trip)]  # fmt: skip


def scene_silent(run: Path, lang: str = "ja") -> tuple[Scene, list[str]]:
    t = TEXT[lang]
    rows = _rows(run)
    r = rows["process_kill"]
    end = r.fault_s + r.disarm_after_fault_s() - 0.5
    a = actor(rows, run, "process_kill", "x500_a", end)
    f = a.flight
    top = f.t[int(np.argmax(np.where((f.t > r.fault_s) & (f.t < end), f.pos[:, 2], -1)))]
    detect = r.fault_s + r.verdict["detect_s"]
    pts = [a.position(r.fault_s), a.position(top), (0, 0, 0), (10, 10, 5), (0, 10, 5)]
    sc = Scene("silent_3d", [a], framed(pts, -125, 18), extent=(-10, 20, -10, 20), trail_r=0.1,
               labels=[Label("SIGKILL", a.position(r.fault_s), (-120, -40)),
                       Label(t["detect"].format(s=r.verdict["detect_s"]), a.position(detect),
                             (170, 30)),
                       Label(t["climb"].format(h=a.position(top)[2] - LANDED_Z_M),
                             a.position(top), (210, 10)),
                       Label(t["landed_home"], (0, 0, 0), (-120, 20))])  # fmt: skip
    return sc, []


def scene_reentry(run: Path, lang: str = "ja") -> tuple[Scene, list[str]]:
    t = TEXT[lang]
    rows = _rows(run)
    out = []
    for name, model in (("link_cut", "x500_a"), ("link_cut_hardened", "x500_b")):
        r = rows[name]
        out.append(actor(rows, run, name, model, r.fault_s + r.disarm_after_fault_s() - 0.3))
    a, b = out
    back = next(t for t, m in a.row.facts.modes if t > a.row.fault_s + 2 and m == "OFFBOARD")
    land_a, land_b = a.position(), b.position()
    da, db = math.hypot(*land_a[:2]), math.hypot(*land_b[:2])
    alt_back = a.position(back)[2] - LANDED_Z_M
    pts = [land_a, land_b, a.position(back), (0, 0, 0), (10, 10, 5)]
    sc = Scene("reentry_3d", [a, b], framed(pts, -120, 22), extent=(-10, 20, -10, 20),
               trail_r=0.1,
               labels=[Label(t["back"].format(h=alt_back), a.position(back), (250, 90)),
                       Label(t["naive_land"].format(d=da), land_a, (-200, 40)),
                       Label(t["hard_land"].format(d=db), land_b, (290, -70))])  # fmt: skip
    return sc, []


SCENES = {"frozen_3d": scene_frozen, "silent_3d": scene_silent, "reentry_3d": scene_reentry}


def build_3d(run: Path, out_dir: Path, work: Path, only: list[str] | None = None) -> list[Path]:
    written = []
    for name, make in SCENES.items():
        if only and name not in only:
            continue
        shots = render_scene(make(run)[0], work / name)  # the 3D view has no words
        for lang in LANGS:  # one render, a composition per language
            scene, titles = make(run, lang)
            suffix = "" if lang == "ja" else f"_{lang}"
            written.append(compose(scene, shots, titles, out_dir / f"{name}{suffix}.png", lang))
    return written
