"""The starter articles quote numbers that live in facts.toml: keep them in step."""

from pathlib import Path

from dronectl.figures_starter import load_facts

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "content/ja/starter"
FACTS = load_facts(STARTER / "facts.toml")


def _article(name: str) -> str:
    return (STARTER / name).read_text()


def test_every_release_version_is_quoted_as_in_facts():
    text = _article("03-software.md")
    for name, v in FACTS["versions"].items():
        assert f"{v['version']} ({v['date']})" in text or (
            v["version"] in text and v["date"] in text
        ), name


def test_market_numbers_match_facts():
    text = _article("01-why-drone-now.md")
    for y in FACTS["market_jp"]["years"]:
        assert f"{y['total']:,}" in text, y["fy"]
    b = next(y for y in FACTS["market_jp"]["years"] if "service" in y)
    for k in ("service", "airframe", "peripheral"):
        assert f"{b[k]:,}億円" in text, k


def test_lineup_prices_match_facts():
    text = _article("02-hardware.md")
    for a in FACTS["aircraft"]:
        if "price_jpy" in a:
            assert f"¥{a['price_jpy']:,}" in text, a["name"]


def test_every_aircraft_has_a_source():
    for a in FACTS["aircraft"]:
        assert a["source"].startswith("https://"), a["name"]
