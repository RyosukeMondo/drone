"""Figures for the starter articles (why drones / hardware / software).

Every number comes from content/ja/starter/facts.toml, which carries its source;
the diagrams are hand-laid but name only things the articles cite.

dronectl starter-figures --facts content/ja/starter/facts.toml --out DIR
"""

import tomllib
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, NullLocator

from dronectl.figures_common import (
    FAULT,
    GRID,
    INK,
    INK2,
    WHITE,
    WIDTH_IN,
    box,
    label,
    save,
    style,
)

SOFT = "#F3F6F8"
ACCENT = "#1F5F8B"  # the one emphasis colour: "this is where the portfolio sits"
TIER = {  # tier -> (colour, Japanese name); order is legend order
    "entry": ("#7FA7C4", "エントリー"),
    "prosumer": ("#1F5F8B", "ミドル"),
    "dev": ("#5B8C5A", "開発キット"),
    "enterprise": ("#15212C", "産業用"),
    "agri": ("#B0772A", "農業用"),
}


def load_facts(path: Path) -> dict:
    return tomllib.loads(path.read_text())


def _source(fig, text: str) -> None:
    fig.text(0.01, 0.005, text, fontsize=6.5, color=INK2, ha="left", va="bottom")


# ── why drones now ───────────────────────────────────────────────────────────


def market(f: dict) -> plt.Figure:
    m = f["market_jp"]
    ys = m["years"]
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.0))
    fig.subplots_adjust(left=0.04, right=0.99, top=0.86, bottom=0.2)
    xs = list(range(len(ys)))
    for x, y in zip(xs, ys, strict=True):
        actual = y["kind"] == "actual"
        ax.bar(
            x,
            y["total"],
            width=0.62,
            color=ACCENT if actual else WHITE,
            edgecolor=ACCENT,
            lw=1.2,
            hatch=None if actual else "////",
            zorder=3,
        )
        label(ax, x, y["total"] + 180, f"{y['total']:,}", weight=500, va="bottom")
    ax.set_xticks(
        xs,
        [
            f"{y['fy']}年度"
            + {"actual": "", "estimate": "\n(見込)", "forecast": "\n(予測)"}[y["kind"]]
            for y in ys
        ],
    )
    ax.axvline(3.5, color=GRID, lw=1, ls=(0, (2, 2)))
    label(ax, 3.5, 9000, "…", color=INK2)
    ax.set_ylim(0, 10500)
    ax.yaxis.set_major_locator(NullLocator())
    ax.spines["left"].set_visible(False)
    ax.tick_params(length=0)
    b = next(y for y in ys if "service" in y)
    fig.text(0.04, 0.95, f"日本のドローンビジネス市場 ({m['unit']})", fontsize=10, weight=500)
    fig.text(
        0.04,
        0.885,
        f"{b['fy']}年度の内訳: サービス {b['service']:,} / 機体 "
        f"{b['airframe']:,} / 周辺サービス {b['peripheral']:,}",
        fontsize=8,
        color=INK2,
    )
    _source(fig, f"出典: {m['source_name']}  斜線は見込・予測")
    return fig


def regulation(f: dict) -> plt.Figure:
    """Vertical timeline: one row per milestone, date | rail | title + detail."""
    ev = f["regulation"]
    row = 1.0
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 0.52 * len(ev) + 0.3))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.02)
    ax.axis("off")
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.6, len(ev) - 0.4)
    ax.plot([17, 17], [-0.3, len(ev) - 0.7], color=GRID, lw=2, zorder=1)
    for i, e in enumerate(ev):
        y = len(ev) - 1 - i * row
        ax.plot(17, y, "o", ms=7, color=ACCENT, mec=WHITE, mew=1.4, zorder=3)
        label(ax, 14, y, e["date"], ha="right", weight=500, color=INK2, size=8)
        label(ax, 20, y + 0.14, e["title"], ha="left", weight=500, size=8.5)
        label(ax, 20, y - 0.2, e["detail"], ha="left", color=INK2, size=7.3)
    return fig


# ── hardware ─────────────────────────────────────────────────────────────────


def _price(a: dict) -> str:
    if "price_jpy" in a:
        return f"¥{a['price_jpy']:,}〜"
    if "price_usd" in a:
        return f"${a['price_usd']:,.0f}〜"
    if "price_eur" in a:
        return f"€{a['price_eur']:,.0f}前後"
    return "価格は販売店経由"


def lineup(f: dict) -> plt.Figure:
    planes = sorted((a for a in f["aircraft"] if a.get("weight_g")), key=lambda a: a["weight_g"])
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.9))
    fig.subplots_adjust(left=0.03, right=0.99, top=0.9, bottom=0.17)
    ax.set_xscale("log")
    ax.set_xlim(60, 250_000)
    ax.set_ylim(-0.8, len(planes) - 0.2)
    ax.spines["left"].set_visible(False)
    ax.yaxis.set_major_locator(NullLocator())
    ticks = [100, 250, 1000, 4000, 10_000, 25_000, 100_000]
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xticklabels(["100 g", "250 g", "1 kg", "4 kg", "10 kg", "25 kg", "100 kg"])
    ax.set_xlabel("機体重量 (対数目盛)")
    for name, g in f["thresholds_g"].items():
        ax.axvline(g, color=FAULT, lw=1, ls=(0, (3, 2)), zorder=1)
        label(ax, g * 1.06, len(planes) - 0.45, name, color=FAULT, ha="left", size=7)
    for i, a in enumerate(planes):
        col = TIER[a["tier"]][0]
        ax.plot(a["weight_g"], i, "o", ms=8, color=col, mec=WHITE, mew=1.2, zorder=4)
        g = a["weight_g"]
        w = f"{g / 1000:.3g} kg" if g >= 1000 else f"{g:g} g"
        w = ("空虚 " if "空虚" in a.get("note", "") else "") + w
        txt = f"{a['name']}  {w} · {_price(a)}"
        right = g < 5_000
        label(
            ax,
            a["weight_g"] * (1.25 if right else 0.8),
            i,
            txt,
            size=7.5,
            ha="left" if right else "right",
        )
    for k, (col, jp) in enumerate(TIER.values()):
        x = 0.03 + k * 0.15
        fig.text(x, 0.94, "●", color=col, fontsize=9, va="center")
        fig.text(x + 0.02, 0.94, jp, fontsize=8, va="center")
    _source(
        fig, "価格はDJI日本ストアの「より」表示、それ以外はメーカー/報道の発表値 (2026-12-03確認)"
    )
    return fig


def _chip(ax, x, y, w, h, title, sub="", *, ec=INK, fc=WHITE, tc=INK):
    box(ax, x, y, w, h, fc=fc, ec=ec, lw=1.1)
    if sub:
        label(ax, x + w / 2, y + h * 0.64, title, weight=500, color=tc, size=8)
        label(ax, x + w / 2, y + h * 0.28, sub, size=6.8, color=INK2, linespacing=1.3)
    else:
        label(ax, x + w / 2, y + h / 2, title, weight=500, color=tc, size=8)


def devkit() -> plt.Figure:
    """The reference PX4 build: what plugs into what, and over which protocol."""
    fig = plt.figure(figsize=(WIDTH_IN, WIDTH_IN * 0.56))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")
    box(ax, 30, 4, 40, 48, fc=SOFT, ec=GRID, z=1)
    label(ax, 50, 49, "機体 (例: Holybro X500 V2 + Pixhawk 6C)", weight=500, size=8)
    _chip(
        ax,
        34,
        25,
        32,
        14,
        "フライトコントローラ",
        "Pixhawk (FMUv6C/6X)\nPX4 または ArduPilot",
        ec=ACCENT,
        tc=ACCENT,
    )
    _chip(ax, 34, 7, 32, 12, "コンパニオンコンピュータ", "Jetson Orin / Raspberry Pi 5")
    _chip(ax, 2, 38, 24, 12, "GNSS (RTK)", "u-blox F9P / X20P")
    _chip(ax, 2, 21, 24, 12, "ESC + モータ", "PWM / DShot")
    _chip(ax, 2, 4, 24, 12, "カメラ・センサ", "MIPI / USB / Ethernet")
    _chip(ax, 74, 38, 24, 12, "送信機 (RC)", "ExpressLRS / CRSF")
    _chip(ax, 74, 21, 24, 12, "地上局", "QGroundControl\nテレメトリ無線")
    _chip(ax, 74, 4, 24, 12, "クラウド / UTM", "LTE・5G経由")
    links = [
        ((26, 44), (34, 35), "UART / CAN"),
        ((26, 27), (34, 29), "DShot"),
        ((26, 10), (34, 12), ""),
        ((74, 44), (66, 35), "CRSF"),
        ((74, 27), (66, 31), "MAVLink"),
        ((74, 10), (66, 12), ""),
        ((50, 19), (50, 25), ""),
    ]
    for p0, p1, txt in links:
        ax.annotate(
            "",
            p1,
            p0,
            arrowprops={
                "arrowstyle": "<|-|>",
                "color": INK2,
                "lw": 1,
                "mutation_scale": 8,
                "shrinkA": 0,
                "shrinkB": 0,
            },
        )
        if txt:
            label(
                ax,
                (p0[0] + p1[0]) / 2,
                (p0[1] + p1[1]) / 2,
                txt,
                size=6.8,
                color=INK2,
                bbox={"fc": WHITE, "ec": "none", "pad": 1.2},
                zorder=5,
            )
    label(ax, 51, 22, "MAVLink / uXRCE-DDS", size=6.8, color=INK2, ha="left")
    return fig


# ── software ─────────────────────────────────────────────────────────────────

STACK = [  # (layer, open source, commercial): top of the drawing first
    (
        "クラウド・運航管理",
        "WebODM (OpenDroneMap)",
        "DJI FlightHub 2 · DroneDeploy · Auterion Suite\nTerra UTM · KDDIスマートドローン",
    ),
    (
        "地上局・業務アプリ",
        "QGroundControl · Mission Planner\nMAVProxy",
        "DJI Pilot 2 · UgCS · SENSYN CORE\nPix4D · DJI Terra · Metashape",
    ),
    (
        "機上アプリ (自律化)",
        "ROS 2 · MAVSDK · pymavlink\nMAVROS · OpenCV / YOLO",
        "Auterion SDK · DJI Payload SDK\nDJI Mobile SDK v5",
    ),
    (
        "通信・ミドルウェア",
        "MAVLink 2 · uXRCE-DDS",
        "DJI独自プロトコル (非公開)",
    ),
    (
        "フライトスタック",
        "PX4 (BSD-3) · ArduPilot (GPL-3)\nBetaflight · INAV (FPV)",
        "DJI (クローズド) · AuterionOS\nSkydio · ACSL独自FC",
    ),
    (
        "シミュレータ",
        "Gazebo Harmonic/Jetty · ArduPilot SITL\nPegasus (Isaac Sim)",
        "Project AirSim (IAMAI)\nNVIDIA Isaac Sim",
    ),
]
PORTFOLIO_ROWS = {"機上アプリ (自律化)", "通信・ミドルウェア", "フライトスタック", "シミュレータ"}


def stack() -> plt.Figure:
    fig = plt.figure(figsize=(WIDTH_IN, WIDTH_IN * 0.72))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 72)
    ax.axis("off")
    label(ax, 25.5, 69, "オープンソース (デファクト)", weight=500, size=8.5, ha="left")
    label(ax, 63, 69, "商用・ベンダー", weight=500, size=8.5, ha="left")
    row_h, top = 10.6, 66
    for i, (layer, oss, com) in enumerate(STACK):
        y = top - (i + 1) * row_h
        mine = layer in PORTFOLIO_ROWS
        box(ax, 1, y + 0.6, 98, row_h - 1.2, fc=SOFT, ec=GRID, lw=0.8, z=1)
        label(ax, 3, y + row_h / 2, layer, weight=500, ha="left", size=8)
        box(ax, 25, y + 1.4, 36, row_h - 2.8, ec=ACCENT if mine else GRID, lw=1.6 if mine else 0.8)
        label(ax, 43, y + row_h / 2, oss, size=7.3, linespacing=1.35)
        box(ax, 62.5, y + 1.4, 36, row_h - 2.8, ec=GRID, lw=0.8)
        label(ax, 80.5, y + row_h / 2, com, size=7.3, linespacing=1.35, color=INK2)
    label(
        ax,
        25,
        1.5,
        "青枠: このシリーズの故障注入プロジェクトが触っている層 (PX4 SITL + Gazebo + MAVSDK)",
        size=7,
        color=ACCENT,
        ha="left",
    )
    return fig


def build_starter(facts_path: Path, out_dir: Path) -> list[Path]:
    style()
    f = load_facts(facts_path)
    figs = {
        "starter_market": market(f),
        "starter_regulation": regulation(f),
        "starter_lineup": lineup(f),
        "starter_devkit": devkit(),
        "starter_stack": stack(),
    }
    return [save(fig, out_dir / f"{name}.png") for name, fig in figs.items()]
