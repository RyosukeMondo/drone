"""Build the results page for a fault-matrix run from its ULogs.

Everything drawn comes from the autopilot's own log; the harness's verdict
supplies only the fault instant (mapped into ULog time through the OFFBOARD
entry, which both clocks record) and the expected outcome.
"""

import json
import math
from dataclasses import dataclass
from html import escape
from pathlib import Path

import numpy as np

from dronectl.harness import SCENARIOS
from dronectl.ulog import FlightFacts, load

MODE_COLOR = {
    "OFFBOARD": "#2B62A6",
    "AUTO_LOITER": "#B7800B",
    "AUTO_LAND": "#2E8A57",
    "AUTO_RTL": "#7A4FB0",
    "DESCEND": "#2E8A57",
    "AUTO_TAKEOFF": "#8A99A6",
}
MODE_LABEL = {
    "OFFBOARD": "Offboard",
    "AUTO_LOITER": "Hold",
    "AUTO_LAND": "Land",
    "AUTO_RTL": "Return",
    "DESCEND": "Descend",
    "AUTO_TAKEOFF": "Takeoff",
}
OTHER = "#8A99A6"
TIMELINE_LABEL = "Flight mode over time for each scenario, aligned at the fault"
CROSS = '<line x1="-6" y1="-6" x2="6" y2="6"/><line x1="-6" y1="6" x2="6" y2="-6"/>'


@dataclass
class Row:
    name: str
    summary: str
    facts: FlightFacts
    fault_s: float | None  # fault instant in ULog seconds
    verdict: dict
    expect_safe: bool

    def mode_at(self, t: float) -> str:
        current = self.facts.modes[0][1]
        for ts, m in self.facts.modes:
            if ts > t:
                break
            current = m
        return current


def _events(run: Path) -> dict[str, float]:
    out = {}
    for line in (run / "companion.jsonl").read_text().splitlines():
        e = json.loads(line)
        out.setdefault(e["event"], e["t"])
    return out


def load_rows(run_dir: Path) -> list[Row]:
    rows = []
    for name, sc in SCENARIOS.items():
        d = run_dir / name
        if not (d / "flight.ulg").exists():
            continue
        facts = load(d / "flight.ulg")
        verdict = json.loads((d / "verdict.json").read_text())
        fault_s = None
        if verdict["fault_t"] is not None and facts.offboard_entered_s is not None:
            started = _events(d)["offboard_started"]
            fault_s = facts.offboard_entered_s + (verdict["fault_t"] - started)
        rows.append(Row(name, sc.summary, facts, fault_s, verdict, sc.expect_safe))
    if not rows:
        raise FileNotFoundError(f"no scenario ULogs under {run_dir}")
    return rows


def ulog_metrics(r: Row) -> dict:
    """Detection numbers re-derived from the ULog alone."""
    f = r.facts
    m = {"vibration_max": f.vibration_max, "innovation_ratio_max": f.innovation_ratio_max}
    if r.fault_s is None:
        return m
    exit_after = next((t for t, mode in f.modes if t > r.fault_s and mode != "OFFBOARD"), None)
    lost = f.signal_lost_s if f.signal_lost_s and f.signal_lost_s >= r.fault_s - 0.5 else None
    t, x, y = f.track.t, f.track.x, f.track.y
    i0 = int(np.searchsorted(t, r.fault_s))
    after = slice(i0, None)
    exc = float(np.nanmax(np.hypot(x[after] - x[i0], y[after] - y[i0]))) if i0 < t.size else 0.0
    m |= {
        "signal_lost_after_s": None if lost is None else lost - r.fault_s,
        "left_offboard_after_s": None if exit_after is None else exit_after - r.fault_s,
        "mode_after": r.mode_at(exit_after + 0.01) if exit_after else "OFFBOARD",
        "excursion_m": exc,
    }
    return m


# ── SVG drawing ──────────────────────────────────────────────────────────────


def _segments(r: Row, t0: float, t1: float):
    """Yield (mode, xs, ys) runs of the track between t0 and t1 (ULog seconds)."""
    tr = r.facts.track
    sel = (tr.t >= t0) & (tr.t <= t1) & ~np.isnan(tr.x)
    ts, xs, ys = tr.t[sel], tr.x[sel], tr.y[sel]
    if ts.size == 0:
        return
    modes = [r.mode_at(t) for t in ts]
    start = 0
    for i in range(1, len(ts) + 1):
        if i == len(ts) or modes[i] != modes[start]:
            j = min(i + 1, len(ts))  # overlap one point so runs join
            yield modes[start], xs[start:j], ys[start:j]
            start = i


def track_svg(r: Row, size: int = 220, half_m: float = 12.0) -> str:
    """Top view, north up, fixed 24 m x 24 m frame centred on the square."""
    cx, cy = 5.0, 5.0  # square spans 0..10 m north/east

    def px(n, e):
        return ((e - cy + half_m) / (2 * half_m) * size, (half_m - (n - cx)) / (2 * half_m) * size)

    f = r.facts
    t_start = f.offboard_entered_s or 0.0
    t_end = f.track.t[-1]
    parts = [
        f'<svg viewBox="0 0 {size} {size}" class="track" role="img" '
        f'aria-label="Top view of the {escape(r.name)} flight">'
    ]
    for g in range(-10, 21, 5):
        a, _ = px(0, g)
        _, b = px(g, 0)
        parts.append(f'<line x1="{a:.1f}" y1="0" x2="{a:.1f}" y2="{size}" class="grid"/>')
        parts.append(f'<line x1="0" y1="{b:.1f}" x2="{size}" y2="{b:.1f}" class="grid"/>')
    sq = " ".join(
        f"{px(n, e)[0]:.1f},{px(n, e)[1]:.1f}"
        for n, e in [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    )
    parts.append(f'<polyline points="{sq}" class="plan"/>')
    escaped = None
    for mode, xs, ys in _segments(r, t_start, t_end):
        pts = []
        for n, e in zip(xs, ys, strict=True):
            X, Y = px(n, e)
            if not (0 <= X <= size and 0 <= Y <= size):
                escaped = escaped or (n, e)
            pts.append(f"{min(max(X, -2), size + 2):.1f},{min(max(Y, -2), size + 2):.1f}")
        color = MODE_COLOR.get(mode, OTHER)
        parts.append(f'<polyline points="{" ".join(pts)}" stroke="{color}" class="path"/>')
    if r.fault_s is not None:
        i = int(np.searchsorted(f.track.t, r.fault_s))
        if i < f.track.t.size:
            X, Y = px(f.track.x[i], f.track.y[i])
            parts.append(f'<g class="fault" transform="translate({X:.1f},{Y:.1f})">{CROSS}</g>')
    if escaped is not None:
        far = math.hypot(f.track.x[-1] - cx, f.track.y[-1] - cy)
        parts.append(
            f'<text x="{size - 6}" y="{size - 8}" class="escape" text-anchor="end">'
            f"left the frame, {far:.0f} m out</text>"
        )
    parts.append("</svg>")
    return "".join(parts)


def timeline_svg(
    rows: list[Row], width: int = 760, before_s: float = 5.0, after_s: float = 25.0
) -> str:
    label_w, bar_h, gap = 130, 16, 10
    plot_w = width - label_w - 10
    height = len(rows) * (bar_h + gap) + 30

    def x(t):
        return label_w + (t + before_s) / (before_s + after_s) * plot_w

    out = [
        f'<svg viewBox="0 0 {width} {height}" class="timeline" role="img" '
        f'aria-label="{TIMELINE_LABEL}">'
    ]
    for s in range(-5, int(after_s) + 1, 5):
        out.append(
            f'<line x1="{x(s):.1f}" y1="0" x2="{x(s):.1f}" y2="{height - 22}" '
            f'class="{"zero" if s == 0 else "grid"}"/>'
        )
        out.append(
            f'<text x="{x(s):.1f}" y="{height - 6}" text-anchor="middle" class="tick">'
            f"{s:+d} s</text>"
        )
    for k, r in enumerate(rows):
        y = k * (bar_h + gap) + 4
        out.append(f'<text x="0" y="{y + bar_h - 3}" class="rowlabel">{escape(r.name)}</text>')
        if r.fault_s is None:
            out.append(
                f'<text x="{label_w}" y="{y + bar_h - 3}" class="tick">'
                "no fault: reference flight</text>"
            )
            continue
        bounds = [(t - r.fault_s, m) for t, m in r.facts.modes]
        for i, (t, m) in enumerate(bounds):
            t_next = bounds[i + 1][0] if i + 1 < len(bounds) else r.facts.track.t[-1] - r.fault_s
            a, b = max(t, -before_s), min(t_next, after_s)
            if b <= a:
                continue
            out.append(
                f'<rect x="{x(a):.1f}" y="{y}" width="{x(b) - x(a):.1f}" height="{bar_h}" '
                f'fill="{MODE_COLOR.get(m, OTHER)}">'
                f"<title>{escape(m)}</title></rect>"
            )
    out.append("</svg>")
    return "".join(out)


# ── page ─────────────────────────────────────────────────────────────────────


def _mode_label(mode: str | None) -> str:
    return "–" if mode is None else MODE_LABEL.get(mode, mode)


def _fmt(v, unit="", digits=1):
    return "–" if v is None else f"{v:.{digits}f}{unit}"


def render_page(rows: list[Row], template: Path) -> str:
    tiles, table = [], []
    for r in rows:
        m = ulog_metrics(r)
        ok = r.verdict["safe"] == r.expect_safe
        verdict_word = "safe" if r.verdict["safe"] else "unsafe"
        tiles.append(
            f'<figure class="tile {"bad" if not r.verdict["safe"] else ""}">{track_svg(r)}'
            f"<figcaption><b>{escape(r.name)}</b><span>{escape(r.summary)}</span></figcaption>"
            "</figure>"
        )
        table.append(
            "<tr>"
            f"<th scope=row>{escape(r.name)}</th>"
            f"<td>{_fmt(m.get('signal_lost_after_s'), ' s')}</td>"
            f"<td>{_fmt(m.get('left_offboard_after_s'), ' s')}</td>"
            f"<td>{escape(_mode_label(m.get('mode_after')))}</td>"
            f"<td>{_fmt(m.get('excursion_m'), ' m')}</td>"
            f'<td class="{verdict_word}">{verdict_word}</td>'
            f"<td>{'matches' if ok else 'differs'}</td>"
            "</tr>"
        )
    params = rows[0].facts.params
    param_list = "".join(f"<li><code>{k}</code> = {v:g}</li>" for k, v in params.items())
    html = template.read_text()
    return (
        html.replace("{{TILES}}", "\n".join(tiles))
        .replace("{{TABLE}}", "\n".join(table))
        .replace("{{TIMELINE}}", timeline_svg(rows))
        .replace("{{PARAMS}}", param_list)
    )


def build_report(run_dir: Path, out_dir: Path | None = None) -> Path:
    rows = load_rows(run_dir)
    out_dir = out_dir or run_dir / "report"
    out_dir.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).parent / "templates" / "report.html"
    (out_dir / "index.html").write_text(render_page(rows, template))
    metrics = {r.name: ulog_metrics(r) | {"verdict": r.verdict} for r in rows}
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, default=float))
    print(f"report: {out_dir / 'index.html'}")
    return out_dir / "index.html"
