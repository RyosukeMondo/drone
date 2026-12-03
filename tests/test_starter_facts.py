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


def test_x_posts_fit_and_qiita_variant_is_qiita_markdown():
    from dronectl import starter_publish as sp

    platforms, bodies = sp.load(STARTER)
    assert set(platforms["articles"]) == set(bodies)
    for slug, a in platforms["articles"].items():
        assert not sp.check_x([p.replace("{url}", "https://qiita.com/x") for p in a["x"]]), slug
        assert len(a["qiita_tags"]) <= 5, slug
        q = sp.to_qiita(bodies[slug], {sp.PAGES + "02-hardware.md": "Q"}, "FOOT")
        assert ":::message" not in q and ":::note info" in q and not q.startswith("---")
        assert q.rstrip().endswith("FOOT")


def test_x_length_counts_cjk_twice_and_urls_as_23():
    from dronectl.starter_publish import x_length

    assert x_length("abc") == 3
    assert x_length("ドローン") == 8
    assert x_length("see https://example.com/a/very/long/path") == 4 + 23
