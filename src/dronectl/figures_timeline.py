"""Mode-strip timelines aligned at the fault (figures 3-5)."""

import matplotlib.pyplot as plt

from dronectl.figures_common import (
    FAULT,
    GRID,
    INK,
    INK2,
    WHITE,
    WIDTH_IN,
    draw_strip,
    fault_line,
    label,
    mode_segments,
    row_label,
    time_axis,
)  # fmt: skip
from dronectl.report import Row

LO, HI = -3.0, 25.0
DESC = {
    "process_kill": "コンパニオンをSIGKILL",
    "power_loss": "コンパニオンとリンクが同時に停止",
    "link_cut": "リンク切断・対策なし",
    "link_cut_hardened": "リンク切断・対策あり",
    "pilot_takeover": "地上局がLand・対策なし",
    "pilot_takeover_hardened": "地上局がLand・対策あり",
}


def _by_name(rows: list[Row]) -> dict[str, Row]:
    return {r.name: r for r in rows}


def _canvas(n_rows: int, lo=LO, hi=HI, ticks=range(-0, 26, 5), height=None):
    fig, ax = plt.subplots(figsize=(WIDTH_IN, height or 0.62 * n_rows + 1.0))
    fig.subplots_adjust(left=0.27, right=0.985, top=0.9, bottom=0.17)
    time_axis(ax, lo, hi, ticks)
    fault_line(ax)
    ax.set_ylim(-0.6, n_rows - 0.25)
    return fig, ax


def _transition(r: Row, lo=LO, hi=HI) -> float | None:
    """Start of the first non-Offboard segment after the fault."""
    return next((a for a, _, m in mode_segments(r, lo, hi) if a >= 0 and m != "OFFBOARD"), None)


def _detect_label(ax, r: Row, y: float, h: float = 0.34) -> None:
    t, d = _transition(r), r.verdict["detect_s"]
    if t is None or d is None:
        return
    ax.plot([t, t], [y + h / 2, y + h / 2 + 0.1], color=INK, lw=1, zorder=5)
    label(ax, t + 0.2, y + h / 2 + 0.12, f"検知 {d:.1f} s", ha="left", va="bottom", weight=500)


def timeline_silent(rows: list[Row]) -> plt.Figure:
    by = _by_name(rows)
    names = ["process_kill", "power_loss", "link_cut_hardened"]
    fig, ax = _canvas(len(names))
    loss = by[names[0]].facts.params["COM_OF_LOSS_T"]
    ax.axvspan(0, loss, color=FAULT, alpha=0.12, lw=0, zorder=1)
    label(ax, 0.2, 1.01, f"COM_OF_LOSS_T = {loss:g} s", color=INK2, size=8, ha="left",
          va="bottom", transform=ax.get_xaxis_transform())  # fmt: skip
    for i, n in enumerate(names):
        y = len(names) - 1 - i
        draw_strip(ax, by[n], y, LO, HI)
        _detect_label(ax, by[n], y)
        row_label(ax, y, n, DESC[n])
    return fig


def _restore_s(naive: Row) -> float:
    """Link restore instant recorded by the harness, relative to the fault."""
    return naive.verdict["restored_wall"] - naive.verdict["fault_wall"]


def _reentry_s(naive: Row) -> float:
    return next(a for a, _, m in mode_segments(naive, LO, HI) if a > 1 and m == "OFFBOARD")


def timeline_reentry(rows: list[Row]) -> plt.Figure:
    by = _by_name(rows)
    fig, ax = _canvas(2, height=2.7)
    ax.set_ylim(-0.75, 1.95)
    t_back = _restore_s(by["link_cut"])
    ax.axvspan(0, t_back, facecolor="#EEF2F4", hatch="////", edgecolor=GRID, lw=0, zorder=1)
    label(ax, t_back / 2, 1.78, f"リンク断 ({t_back:.0f} s)", color=INK2, weight=500)
    for y, n in ((1, "link_cut"), (0, "link_cut_hardened")):
        draw_strip(ax, by[n], y, LO, HI)
        row_label(ax, y, n, DESC[n])
    t_in = _reentry_s(by["link_cut"])
    ax.plot([t_in, t_in], [1.17, 1.4], color=INK, lw=1, zorder=5)
    label(ax, t_in + 0.2, 1.4, "リンク復帰 → オフボードに戻る", ha="left", va="bottom",
          weight=500)  # fmt: skip
    land = next((c for c in by["link_cut"].facts.flight_commands
                 if c["command"] == "NAV_LAND"), None)  # fmt: skip
    if land:
        t = land["t"] - by["link_cut"].fault_s
        ax.plot([t, t], [0.83, 0.62], color=INK, lw=1, zorder=5)
        label(ax, t + 0.2, 0.58, "コンパニオンが Land を指令", ha="left", va="top", weight=500)
    return fig


def _commands(r: Row) -> list[dict]:
    """Flight commands PX4 logged after the fault; always includes the GCS one nearest to it."""
    f = r.fault_s
    cmds = [c for c in r.facts.flight_commands if c["t"] >= f]
    gcs = [c for c in r.facts.flight_commands if c["source_system"] == 255]
    if gcs and not any(c["source_system"] == 255 for c in cmds):
        cmds.append(min(gcs, key=lambda c: abs(c["t"] - f)))
    return cmds


def timeline_takeover(rows: list[Row]) -> plt.Figure:
    by = _by_name(rows)
    names = ["pilot_takeover", "pilot_takeover_hardened"]
    lo, hi = -1.0, 13.0
    fig, ax = _canvas(2, lo, hi, range(0, 13, 2), height=2.5)
    ax.set_ylim(-0.95, 1.5)
    for i, n in enumerate(names):
        r, y = by[n], 1 - i
        draw_strip(ax, r, y, lo, hi, min_label_s=1.2)
        row_label(ax, y, n, DESC[n])
        end = r.disarm_after_fault_s()
        if end is not None and end < hi:
            label(ax, end + 0.15, y, f"着陸完了 {end:.1f} s", ha="left", color=INK2, size=8)
        cmds = _commands(r)
        for c in cmds:
            t, gcs = c["t"] - r.fault_s, c["source_system"] == 255
            col = INK if gcs else FAULT
            ax.plot([t, t], [y - 0.2, y - 0.4], color=col, lw=1.6, zorder=6)
            ax.plot(t, y - 0.47, "^", ms=5.5, color=col, mec=WHITE, mew=0.6, zorder=6)
            who = "地上局" if gcs else "コンパニオン"
            label(ax, t + 0.3, y - 0.5, f"{who}: {c['command']}", ha="left", va="center",
                  weight=500, color=INK if gcs else FAULT)  # fmt: skip
        n_comp = sum(c["source_system"] != 255 for c in cmds)
        sp = float(r.facts.setpoint_t[-1]) - r.fault_s
        note = f"コンパニオン: モード指令 {n_comp}件\n速度Setpointは {sp:.1f} s まで送信"
        label(ax, hi, y - 0.5, note,
              ha="right", color=INK2, size=8, linespacing=1.4)  # fmt: skip
    return fig
