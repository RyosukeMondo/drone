"""Build the results page for a fault-matrix run from its ULogs.

Everything drawn comes from the autopilot's own log; the harness's verdict
supplies only the fault instant (mapped into ULog time through the OFFBOARD
entry, which both clocks record) and the expected outcome.
"""

import json
import math
import re
import shutil
from dataclasses import dataclass
from html import escape
from pathlib import Path

import numpy as np

from dronectl.harness import SCENARIOS
from dronectl.repeat import spread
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
    "DISARMED": "Landed",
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
    verdict: dict  # verdict.json written by the harness: the single source of results
    expect: str

    @property
    def fault_s(self) -> float | None:
        return self.verdict.get("fault_ulog_s")

    @property
    def safe(self) -> bool:
        return self.verdict["outcome"] == "safe"

    @property
    def meets_expectation(self) -> bool:
        return self.verdict["outcome"] == self.expect

    def disarm_after_fault_s(self) -> float | None:
        """Seconds from the fault to the first disarm after it, if any."""
        if self.fault_s is None:
            return None
        return next((t - self.fault_s for t, armed in self.facts.armed
                     if t > self.fault_s and not armed), None)  # fmt: skip

    def mode_at(self, t: float) -> str:
        """Flight mode, or DISARMED once landed after the fault (PX4 then reports
        the user-intended mode, which would read as the companion back in control)."""
        disarm = self.disarm_after_fault_s()
        if disarm is not None and t >= self.fault_s + disarm:
            return "DISARMED"
        return self.facts.mode_at(t)

    @property
    def signal_lost_after_s(self) -> float | None:
        """PX4's own offboard-signal-lost flag, relative to the fault."""
        lost, f = self.facts.signal_lost_s, self.fault_s
        if lost is None or f is None or lost < f:
            return None
        return lost - f


def load_rows(run_dir: Path) -> list[Row]:
    rows = []
    for name, sc in SCENARIOS.items():
        d = run_dir / name
        if not (d / "verdict.json").exists():
            continue
        rows.append(
            Row(
                name,
                sc.summary,
                load(d / "flight.ulg"),
                json.loads((d / "verdict.json").read_text()),
                sc.expect,
            )
        )
    if not rows:
        raise FileNotFoundError(f"no scenario results under {run_dir}")
    return rows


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
    rows: list[Row], width: int = 800, before_s: float = 5.0, after_s: float = 25.0
) -> str:
    label_w, bar_h, gap = 180, 16, 10
    plot_w = width - label_w - 30  # room for the last tick label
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
                f'<text x="{x(0) + 6:.1f}" y="{y + bar_h - 3}" class="tick">'
                "no fault: reference flight</text>"
            )
            continue
        # After disarm PX4 reports the user-intended mode again; that is not
        # flight, so each bar ends at the disarm.
        end = r.disarm_after_fault_s()
        end = r.facts.track.t[-1] - r.fault_s if end is None else end
        bounds = [(t - r.fault_s, m) for t, m in r.facts.modes]
        for i, (t, m) in enumerate(bounds):
            t_next = bounds[i + 1][0] if i + 1 < len(bounds) else end
            a, b = max(t, -before_s), min(t_next, end, after_s)
            if b <= a:
                continue
            out.append(
                f'<rect x="{x(a):.1f}" y="{y}" width="{x(b) - x(a):.1f}" height="{bar_h}" '
                f'fill="{MODE_COLOR.get(m, OTHER)}">'
                f"<title>{escape(m)}</title></rect>"
            )
        if end < after_s - 2:
            out.append(f'<text x="{x(end) + 6:.1f}" y="{y + bar_h - 3}" class="tick">'
                       "landed, disarmed</text>")  # fmt: skip
    out.append("</svg>")
    return "".join(out)


# ── page ─────────────────────────────────────────────────────────────────────


STILL_FLYING_M_S = 0.5


def verdict_word(v: dict) -> str:
    if v["outcome"] == "safe" and not v.get("robust", True):
        return "marginal"
    return v["outcome"]


def drift_text(v: dict) -> str:
    if v["fault_t"] is None:
        return "–"
    if v.get("final_speed_m_s", 0) > STILL_FLYING_M_S:
        return f"≥ {v['excursion_m']:.0f} m, still {v['final_speed_m_s']:.1f} m/s"
    return f"{v['excursion_m']:.1f} m"


def _mode_label(mode: str | None) -> str:
    return "–" if mode is None else MODE_LABEL.get(mode, mode)


def _fmt(v, unit="", digits=1):
    return "–" if v is None else f"{v:.{digits}f}{unit}"


def render_page(rows: list[Row], template: Path, narrative: dict[str, str]) -> str:
    tiles, table = [], []
    for r in rows:
        v = r.verdict
        word = verdict_word(v)
        tiles.append(
            f'<figure class="tile {"" if word == "safe" else "bad"}">{track_svg(r)}'
            f"<figcaption><b>{escape(r.name)}</b><span>{escape(r.summary)}</span></figcaption>"
            "</figure>"
        )
        table.append(
            "<tr>"
            f"<th scope=row>{escape(r.name)}</th>"
            f"<td>{_fmt(r.signal_lost_after_s, ' s')}</td>"
            f"<td>{_fmt(v['detect_s'], ' s')}</td>"
            f"<td>{escape(_mode_label(v['first_mode_after']))}</td>"
            f"<td>{drift_text(v)}</td>"
            f"<td>{'yes' if v.get('reentered_offboard') else 'no'}</td>"
            f'<td class="{word}">{word}</td>'
            f"<td>{'as expected' if r.meets_expectation else 'differs'}</td>"
            "</tr>"
        )
    params = "".join(f"<li><code>{k}</code> = {v:g}</li>" for k, v in rows[0].facts.params.items())
    html = template.read_text()
    fills = {
        "TILES": "\n".join(tiles),
        "TABLE": "\n".join(table),
        "TIMELINE": timeline_svg(rows),
        "PARAMS": params,
    } | narrative
    for key, value in fills.items():
        html = html.replace("{{" + key + "}}", value)
    if "{{" in html:
        raise ValueError(f"unfilled placeholder in template: {html[html.index('{{') :][:40]}")
    return html


def repeat_table(run_dirs: list[Path]) -> str:
    def rng(r, unit):
        if r is None:
            return "–"
        lo, hi = r
        return f"{lo:.2f}{unit}" if abs(hi - lo) < 0.005 else f"{lo:.2f} to {hi:.2f}{unit}"

    body = "".join(
        f"<tr><th scope=row>{escape(s.scenario)}</th>"
        f'<td class="{"safe" if s.met == s.runs else "unsafe"}">{s.met} of {s.runs}</td>'
        f"<td>{rng(s.detect_s, ' s')}</td><td>{rng(s.drift_m, ' m')}</td></tr>"
        for s in spread(run_dirs)
    )
    return (
        f"<h2>Repeatability across {len(run_dirs)} runs</h2>"
        "<p>The whole matrix was run again from fresh containers. A behaviour that "
        "happened once is an anecdote; these ranges are what the page claims.</p>"
        '<div class="scroll"><table><thead><tr><th scope=col>Scenario</th>'
        "<th scope=col>Runs as expected</th><th scope=col>Leaves offboard</th>"
        f"<th scope=col>Drift off course</th></tr></thead><tbody>{body}</tbody></table></div>"
    )


TOKEN = re.compile(r"\{([a-z_]+)\.([A-Za-z_]+)\}")


def resolve_numbers(text: str, rows: list[Row]) -> str:
    """Replace {scenario.field} / {params.NAME} with values from this run, so
    prose never carries a number the data does not."""
    by_name = {r.name: r for r in rows}

    def value(m: re.Match) -> str:
        scope, key = m.group(1), m.group(2)
        if scope == "params":
            return f"{rows[0].facts.params[key]:g}"
        if scope not in by_name:
            raise KeyError(f"narrative names scenario {scope!r}, not in this run")
        v = by_name[scope].verdict[key]
        if v is None:
            raise ValueError(f"narrative uses {scope}.{key}, which is empty in this run")
        return f"{v:.0f}" if key == "excursion_m" and v >= 20 else f"{v:.1f}"

    return TOKEN.sub(value, text)


def render_content(content_dir: Path, rows: list[Row], out_dir: Path) -> list[Path]:
    """Render every *.tmpl.md under content_dir with this run's numbers."""
    written = []
    for tmpl in sorted(content_dir.rglob("*.tmpl.md")):
        dest = out_dir / tmpl.relative_to(content_dir).with_name(tmpl.name.replace(".tmpl", ""))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(resolve_numbers(tmpl.read_text(), rows))
        written.append(dest)
    return written


def build_report(run_dir: Path, out_dir: Path | None = None,
                 also: list[Path] | None = None, content: Path | None = None) -> Path:  # fmt: skip
    rows = load_rows(run_dir)
    out_dir = out_dir or run_dir / "report"
    out_dir.mkdir(parents=True, exist_ok=True)
    here = Path(__file__).parent / "templates"
    narrative = {k: resolve_numbers(v, rows) for k, v in
                 json.loads((here / "narrative.json").read_text()).items()}  # fmt: skip
    narrative["REPEAT"] = repeat_table([run_dir, *(also or [])]) if also else ""
    (out_dir / "index.html").write_text(render_page(rows, here / "report.html", narrative))
    shutil.copytree(here / "fonts", out_dir / "fonts", dirs_exist_ok=True)
    if content is not None:
        for p in render_content(content, rows, out_dir / "content"):
            print(f"content: {p}")
    print(f"report: {out_dir / 'index.html'}")
    return out_dir / "index.html"
