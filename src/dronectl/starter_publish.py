"""Turn the starter articles (Zenn-flavoured Markdown) into each platform's form.

One body per article lives in content/ja/starter/NN-*.md; the per-platform copy
(Qiita title and tags, X thread, LinkedIn post) lives in platforms.toml. This
module renders the Qiita variant, the paste-ready SNS sheet, and posts to Qiita.

dronectl starter-sns content/ja/starter --out DIR           render variants
QIITA_TOKEN=... dronectl starter-sns content/ja/starter --post-qiita
"""

import json
import os
import re
import tomllib
import urllib.request
from pathlib import Path

QIITA_API = "https://qiita.com/api/v2"
PAGES = "https://ryosukemondo.github.io/drone/content/ja/starter/"
X_LIMIT = 280  # weighted length per post (twitter-text v3)
X_URL = 23  # every link counts as 23
_LIGHT = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))  # weight 1; the rest weigh 2


def split_front(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    front = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        front[k.strip()] = v.strip().strip('"')
    return front, text[m.end() :]


def load(starter: Path) -> tuple[dict, dict[str, str]]:
    platforms = tomllib.loads((starter / "platforms.toml").read_text())
    bodies = {p.stem: p.read_text() for p in sorted(starter.glob("0*.md"))}
    return platforms, bodies


def qiita_state(starter: Path) -> dict[str, str]:
    p = starter / "qiita.json"
    return json.loads(p.read_text()) if p.exists() else {}


def link_map(platforms: dict, state: dict[str, str]) -> dict[str, str]:
    """Pages URL of each article -> its Qiita URL, for the ones already posted."""
    user = platforms["qiita"]["user"]
    out = {
        f"{PAGES}{slug}.md": f"https://qiita.com/{user}/items/{iid}" for slug, iid in state.items()
    }
    out[platforms["main_article"]["pages"]] = platforms["main_article"]["qiita"]
    return out


def to_qiita(text: str, links: dict[str, str], footer: str) -> str:
    """Zenn callouts -> Qiita notes; series links -> Qiita URLs; Qiita-style footer."""
    _, body = split_front(text)
    body = re.sub(r"^:::message alert$", ":::note warn", body, flags=re.M)
    body = re.sub(r"^:::message$", ":::note info", body, flags=re.M)
    for src, dst in links.items():
        body = body.replace(src, dst)
    return body.rstrip() + "\n\n" + footer.strip() + "\n"


def x_length(text: str) -> int:
    """X's weighted length: CJK and emoji count 2, Latin 1, any URL 23."""
    urls = re.findall(r"https?://\S+", text)
    text = re.sub(r"https?://\S+", "", text)
    light = sum(any(a <= ord(c) <= b for a, b in _LIGHT) for c in text)
    return light + 2 * (len(text) - light) + X_URL * len(urls)


def check_x(posts: list[str]) -> list[str]:
    """Problems with an X thread: posts over the weighted length limit."""
    return [f"post {i + 1}: {x_length(p)}/{X_LIMIT}" for i, p in enumerate(posts)
            if x_length(p) > X_LIMIT]  # fmt: skip


def sns_sheet(platforms: dict, links: dict[str, str]) -> str:
    out = ["# 入門シリーズ: SNS投稿シート (X / LinkedIn)", ""]
    for slug, a in platforms["articles"].items():
        url = links.get(f"{PAGES}{slug}.md", f"{PAGES}{slug}.md")
        out += [f"## {a['qiita_title']}", "", f"記事: {url}", "", "### X (スレッド)", ""]
        for i, post in enumerate(a["x"], 1):
            out += [f"**{i}/{len(a['x'])}**", "", post.replace("{url}", url).strip(), ""]
        out += ["### LinkedIn", "", a["linkedin"].replace("{url}", url).strip(), ""]
    return "\n".join(out)


def render(starter: Path, out_dir: Path) -> list[Path]:
    platforms, bodies = load(starter)
    links = link_map(platforms, qiita_state(starter))
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for slug, text in bodies.items():
        p = out_dir / f"qiita-{slug}.md"
        p.write_text(to_qiita(text, links, platforms["qiita"]["footer"]))
        written.append(p)
    sheet = out_dir / "sns.md"
    sheet.write_text(sns_sheet(platforms, links))
    return [*written, sheet]


def _qiita(method: str, path: str, token: str, payload: dict | None = None) -> dict:
    req = urllib.request.Request(
        QIITA_API + path,
        method=method,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def post_qiita(starter: Path, token: str) -> dict[str, str]:
    """Create each article on Qiita once, then update in place; cross-links resolve
    to Qiita URLs on the pass after every article has an id (run twice)."""
    platforms, bodies = load(starter)
    state = qiita_state(starter)
    links = link_map(platforms, state)
    for slug, text in bodies.items():
        a = platforms["articles"][slug]
        item = {
            "title": a["qiita_title"],
            "body": to_qiita(text, links, platforms["qiita"]["footer"]),
            "tags": [{"name": t, "versions": []} for t in a["qiita_tags"]],
            "private": False,
        }
        if slug in state:
            _qiita("PATCH", f"/items/{state[slug]}", token, item)
        else:
            state[slug] = _qiita("POST", "/items", token, item)["id"]
            (starter / "qiita.json").write_text(json.dumps(state, indent=2) + "\n")
    return state


def main_post(starter: Path) -> dict[str, str]:
    token = os.environ.get("QIITA_TOKEN")
    if not token:
        raise SystemExit("QIITA_TOKEN is not set (secret exec login/qiita/token -- ...)")
    return post_qiita(starter, token)
