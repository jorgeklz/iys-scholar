"""Fetch the journal's Google Scholar metrics and draw them as an SVG (stdlib only)."""
import html
import json
import os
import re
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

SCHOLAR_ID = "d8OEGt8AAAAJ"
JOURNAL = "Informática y Sistemas"
DOCS = Path(__file__).parent / "docs"
ECUADOR = timezone(timedelta(hours=-5))
YEARS_SHOWN = 5


def fetch_author(start: int = 0) -> dict:
    # Google Scholar has no API and challenges automated requests, so the data comes through SerpApi
    query = urlencode({"engine": "google_scholar_author", "author_id": SCHOLAR_ID,
                       "hl": "en", "num": 100, "start": start, "api_key": os.environ["SERPAPI_KEY"]})
    with urllib.request.urlopen(f"https://serpapi.com/search.json?{query}", timeout=60) as response:
        return json.load(response)


def parse_metrics(payload: dict) -> dict:
    table = {name: values for row in payload["cited_by"]["table"] for name, values in row.items()}
    recent_key = next(k for k in table["citations"] if k != "all")
    graph = {int(p["year"]): int(p["citations"]) for p in payload["cited_by"]["graph"]}
    last = max(graph)
    return {
        "since": int(recent_key.rsplit("_", 1)[-1]),
        **{key: [table[name]["all"], table[name][recent_key]]
           for key, name in (("citations", "citations"), ("h_index", "h_index"), ("i10_index", "i10_index"))},
        # Years without citations may be missing from the graph
        "per_year": {y: graph.get(y, 0) for y in range(last - YEARS_SHOWN + 1, last + 1)},
        "history": {y: graph.get(y, 0) for y in range(min(graph), last + 1)},
    }


def title_key(title: str) -> str:
    # The journal website builds the same key from the article title
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", title).lower())


def article_citations(first_page: dict) -> dict:
    """Citations of every article in the journal profile (one search per 100 articles)."""
    articles, page, start = {}, first_page, 0
    while True:
        for item in page.get("articles", []):
            cited = item.get("cited_by") or {}
            entry = {"count": cited.get("value") or 0, "url": cited.get("link") or item.get("link")}
            key = title_key(item["title"])
            if key not in articles or entry["count"] > articles[key]["count"]:
                articles[key] = entry
        if len(page.get("articles", [])) < 100:
            return articles
        start += 100
        page = fetch_author(start)


def nice_step(maximum: int, ticks: int = 4) -> int:
    raw = max(maximum, 1) / ticks
    magnitude = 10 ** (len(str(int(raw))) - 1)
    return next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw and (m * magnitude) % 1 == 0)


def text(x, y, content, size=13, anchor="start", color="#222", extra=""):
    return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{color}" {extra}>{content}</text>')


def render_svg(data: dict, updated: datetime) -> str:
    google = "".join(f'<tspan fill="{c}">{l}</tspan>' for l, c in
                     zip("Google", ("#4285F4", "#EA4335", "#FBBC05", "#4285F4", "#34A853", "#EA4335")))
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 392" width="260" height="392" '
        'font-family="Arial, Helvetica, sans-serif">',
        '<rect width="260" height="392" fill="#fff"/>',
        text(130, 26, f'{google} <tspan fill="#777">Scholar</tspan>', 22, "middle"),
        text(130, 56, html.escape(JOURNAL), 16, "middle", "#1a0dab", 'font-weight="bold"'),
        text(172, 90, "All", anchor="end"),
        text(250, 90, f'Since {data["since"]}', anchor="end"),
        '<line x1="10" x2="250" y1="100" y2="100" stroke="#ddd"/>',
    ]
    rows = (("Citations", "citations"), ("h-index", "h_index"), ("i10-index", "i10_index"))
    for i, (label, key) in enumerate(rows):
        y = 120 + 22 * i
        parts.append(text(14, y, label, color="#1a0dab"))
        parts += [text(x, y, value, anchor="end") for x, value in zip((172, 250), data[key])]

    top, base = 196, 336
    counts = data["per_year"]
    step = int(nice_step(max(counts.values())))
    ceiling = step * 4
    for k in range(5):
        y = base - (base - top) * k / 4
        parts.append(f'<line x1="10" x2="216" y1="{y}" y2="{y}" stroke="#eee"/>')
        parts.append(text(250, y + 4, step * k, 11, "end", "#777"))
    slot = 206 / len(counts)
    for i, (year, count) in enumerate(counts.items()):
        height = (base - top) * count / ceiling
        center = 10 + slot * (i + 0.5)
        parts.append(f'<rect x="{center - 11:.1f}" y="{base - height:.1f}" width="22" '
                     f'height="{height:.1f}" fill="#777"><title>{year}: {count}</title></rect>')
        parts.append(text(f"{center:.1f}", 352, year, 11, "middle", "#777"))

    parts.append(text(130, 380, f"Updated: {updated:%B %-d, %Y}", 11, "middle", "#555"))
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    # Any failure raises before writing, so the last good chart stays online
    payload = fetch_author()
    data = parse_metrics(payload)
    articles = article_citations(payload)
    updated = datetime.now(ECUADOR)
    DOCS.mkdir(exist_ok=True)
    (DOCS / "scholar.svg").write_text(render_svg(data, updated), encoding="utf-8")
    record = {"updated": updated.isoformat(timespec="seconds"), **data}
    (DOCS / "scholar.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    (DOCS / "citations.json").write_text(
        json.dumps({"updated": record["updated"], "articles": articles}, indent=1), encoding="utf-8")
    print(record)
    print(f"{len(articles)} articles with citation counts")


if __name__ == "__main__":
    main()
