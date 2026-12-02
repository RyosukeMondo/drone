"""Hand-laid diagrams: test topology (figure 1) and the failsafe decision (figure 2)."""

import matplotlib.pyplot as plt

from dronectl.figures_common import (
    FAULT,
    GRID,
    INK,
    INK2,
    MODE_COLOR,
    WHITE,
    WIDTH_IN,
    arrow,
    box,
    label,
)  # fmt: skip
from dronectl.harness import SUPERVISOR_TIMEOUT_S
from dronectl.report import Row

SOFT = "#F3F6F8"


def _canvas(w: float, h: float):
    fig = plt.figure(figsize=(WIDTH_IN, WIDTH_IN * h / w))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, w)
    ax.set_ylim(-2.5 if h == 78 else 0, h)
    ax.axis("off")
    return fig, ax


def _node(ax, x, y, w, h, title, sub=None, *, ec=INK, fc=WHITE, ls="-", lw=1.2, tc=INK):
    box(ax, x, y, w, h, ec=ec, fc=fc, ls=ls, lw=lw)
    if sub:
        label(ax, x + w / 2, y + h * 0.66, title, weight=500, color=tc)
        label(ax, x + w / 2, y + h * 0.3, sub, size=7.5, color=INK2 if tc == INK else tc,
              linespacing=1.35)  # fmt: skip
    else:
        label(ax, x + w / 2, y + h / 2, title, weight=500, color=tc)


def architecture() -> plt.Figure:
    fig, ax = _canvas(100, 72)
    box(ax, 35, 2, 33, 66, fc=SOFT, ec=GRID, lw=1.2, z=1)
    label(ax, 51.5, 64.5, "ハーネス (判定役)", weight=500)
    _node(ax, 1, 37, 28, 22, "コンパニオンアプリ", "MAVSDK v4\n20 Hzで速度を指令")
    _node(ax, 1, 4, 28, 20, "スーパーバイザ (hardenedのみ)",
          f"判断ループが {SUPERVISOR_TIMEOUT_S:g} s\n止まったらkill", ec=INK2)  # fmt: skip
    arrow(ax, (15, 24), (15, 37), color=INK2)
    label(ax, 16.5, 30.5, "kill", ha="left", color=INK2, weight=500)
    _node(ax, 39, 36, 25, 22, "UDPリレー", "リンクを切断できる")
    _node(ax, 39, 9, 25, 22, "オブザーバ", "pymavlink\n地上局として振る舞う")
    _node(ax, 74, 34, 25, 26, "PX4 v1.17.0 SITL", "Gazebo Harmonic\n(x500, docker)")
    _node(ax, 74, 2, 25, 12, "判定・図・動画", ec=INK2)
    arrow(ax, (29, 48), (39, 48), style="<|-|>")
    label(ax, 34, 50.2, "UDP 14541", size=7.5, color=INK2)
    arrow(ax, (64, 48), (74, 48), style="<|-|>")
    label(ax, 69, 50.2, "UDP 14540", size=7.5, color=INK2)
    label(ax, 69, 45.6, "(offboard)", size=7.5, color=INK2)
    ax.plot([64, 86.5], [20, 20], color=INK, lw=1.4, zorder=3)
    arrow(ax, (86.5, 20), (86.5, 34), style="<|-|>")
    label(ax, 75.3, 22, "UDP 14550 (GCS)", size=7.5, color=INK2, ha="center")
    arrow(ax, (95, 34), (95, 14))
    label(ax, 93.8, 24, "ULog", size=7.5, color=INK2, ha="right")
    arrow(ax, (68, 6), (74, 6), color=INK2)
    label(ax, 51.5, 5.2, "verdict.json", size=7.5, color=INK2)
    ax.plot([35, 15, 15], [62.5, 62.5, 60], color=FAULT, lw=1.6, zorder=3)
    arrow(ax, (15, 61), (15, 59.05), color=FAULT, lw=1.6)
    label(ax, 1, 66.5, "故障注入: SIGTERM / SIGKILL / SIGUSR1/2", color=FAULT, weight=500,
          ha="left")  # fmt: skip
    return fig


def failsafe(params: dict[str, float]) -> plt.Figure:
    p = {k: f"{v:g}" for k, v in params.items()}
    fig, ax = _canvas(100, 78)
    cx, w = 30, 50
    taken, muted = INK, INK2
    _node(ax, cx - w / 2, 66, w, 11, "オフボード指令が途絶",
          f"COM_OF_LOSS_T = {p['COM_OF_LOSS_T']} s 経過", ec=taken, lw=1.8)  # fmt: skip
    arrow(ax, (cx, 66), (cx, 61), color=taken, lw=1.8)
    _node(ax, cx - w / 2, 50, w, 11, "設定上の動作",
          f"COM_OBL_RC_ACT = {p['COM_OBL_RC_ACT']} (Position)", ec=taken, lw=1.8)  # fmt: skip
    arrow(ax, (cx, 50), (cx, 45), color=taken, lw=1.8)
    dy, dh = 31, 14
    ax.fill([cx, cx + 25, cx, cx - 25], [dy + dh, dy + dh / 2, dy, dy + dh / 2], fc=WHITE,
            ec=taken, lw=1.8, zorder=2)  # fmt: skip
    label(ax, cx, dy + dh / 2 + 2.4, "RC/ジョイスティックはあるか?", weight=500)
    label(
        ax,
        cx,
        dy + dh / 2 - 2.6,
        f"COM_RC_IN_MODE = {p['COM_RC_IN_MODE']}",
        size=7.5,
        color=INK2,
    )
    label(ax, cx + 1.5, dy - 5, "いいえ (どちらも未接続)", ha="left", color=taken, weight=500)
    arrow(ax, (cx, dy), (cx, 21), color=taken, lw=1.8)
    arrow(ax, (cx + 25, dy + dh / 2), (73, dy + dh / 2), color=muted, ls=(0, (4, 3)), lw=1.2)
    label(ax, 66, dy + dh / 2 + 2.2, "はい", color=muted, weight=500)
    _node(ax, 73, dy + dh / 2 - 5.5, 26, 11, "Position", "手動で操縦を続ける", ec=muted,
          ls=(0, (4, 3)), lw=1.2, tc=muted)  # fmt: skip
    _node(ax, cx - w / 2, 10, w, 11, "手動操縦喪失時の動作",
          f"NAV_RCL_ACT = {p['NAV_RCL_ACT']}", ec=taken, lw=1.8)  # fmt: skip
    arrow(ax, (cx, 10), (cx, 6.4), color=taken, lw=1.8)
    box(ax, cx - 14, -1, 28, 7.4, fc=MODE_COLOR["AUTO_RTL"], ec=MODE_COLOR["AUTO_RTL"], r=3.5)
    label(ax, cx, 2.7, "Return (帰還)", weight=500, color=WHITE)
    label(ax, 99, -0.5, "出典: PX4 v1.17.0 failsafe.cpp checkModeFallback()", size=7.5,
          color=INK2, ha="right")  # fmt: skip
    return fig


def params_of(rows: list[Row]) -> dict[str, float]:
    return rows[0].facts.params
