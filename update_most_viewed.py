"""Publish the journal's most viewed articles of the last 30 days (stdlib only)."""
import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlencode

BASE = "https://revistas.utm.edu.ec/index.php/Informaticaysistemas"
OUTPUT = Path(__file__).parent / "docs" / "most_viewed.json"
TOTALS_OUTPUT = OUTPUT.with_name("article_stats.json")
STATS_START = date(2001, 1, 1)  # earliest date the OJS statistics API accepts
ECUADOR = timezone(timedelta(hours=-5))
DAYS, TOP, PAGE = 30, 5, 100


def open_url(opener, url: str, form: dict | None = None) -> str:
    body = urlencode(form).encode() if form else None
    with opener.open(url, data=body, timeout=60) as response:
        return response.read().decode("utf-8")


def sign_in(opener, user: str, password: str) -> None:
    token = re.search(r'name="csrfToken" value="([^"]+)"', open_url(opener, f"{BASE}/login")).group(1)
    open_url(opener, f"{BASE}/login/signIn",
             {"csrfToken": token, "username": user, "password": password})


def fetch_stats(opener, start: date, end: date) -> list[dict]:
    items, offset = [], 0
    while True:
        query = urlencode({"dateStart": start, "dateEnd": end, "count": PAGE, "offset": offset})
        page = json.loads(open_url(opener, f"{BASE}/api/v1/stats/publications?{query}"))
        items += page["items"]
        offset += PAGE
        if offset >= page["itemsMax"]:
            return items


def period_label(start: date, end: date) -> str:
    first = f"{start.day} {start:%B}" + (f" {start.year}" if start.year != end.year else "")
    return f"Abstract views, {first} – {end.day} {end:%B %Y}."


def top_articles(items: list[dict]) -> list[dict]:
    viewed = [item for item in items if item["abstractViews"] > 0]
    if not viewed:
        raise ValueError("OJS returned no views for the period")
    best = sorted(viewed, key=lambda item: item["abstractViews"], reverse=True)[:TOP]
    return [{"title": item["publication"]["fullTitle"]["en_US"].strip(),
             "authors": item["publication"]["authorsStringShort"],
             "url": item["publication"]["urlPublished"],
             "views": item["abstractViews"]} for item in best]


def article_totals(items: list[dict]) -> dict[str, list[int]]:
    """All-time [abstract views, file downloads] of each article, keyed by article id."""
    totals = {item["publication"]["urlPublished"].rsplit("/", 1)[-1]:
              [item["abstractViews"], item["galleyViews"]]
              # records of withdrawn publications come without a public address
              for item in items if item["publication"].get("urlPublished")}
    if not any(views for views, _ in totals.values()):
        raise ValueError("OJS returned no all-time views")
    return totals


def publication_year(opener, url: str) -> int:
    # The article page always states its publication date for Google Scholar
    return int(re.search(r'name="citation_date" content="(\d{4})', open_url(opener, url)).group(1))


def main() -> None:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    user, password = os.environ.get("OJS_USER"), os.environ.get("OJS_PASSWORD")
    if not (user and password):
        open_url(opener, f"{BASE}/login")
        print("OJS is reachable; set the OJS_USER and OJS_PASSWORD secrets to update the list.")
        return
    sign_in(opener, user, password)
    end = datetime.now(ECUADOR).date() - timedelta(days=1)
    start = end - timedelta(days=DAYS - 1)
    # Any failure raises before writing, so the last good list stays online
    record = {"period": period_label(start, end),
              "articles": top_articles(fetch_stats(opener, start, end))}
    for article in record["articles"]:
        article["year"] = publication_year(opener, article["url"])
    totals = {"updated": f"{end.day} {end:%B %Y}",
              "articles": article_totals(fetch_stats(opener, STATS_START, end))}
    OUTPUT.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    TOTALS_OUTPUT.write_text(json.dumps(totals, separators=(",", ":")), encoding="utf-8")
    print(record["period"], len(record["articles"]))


if __name__ == "__main__":
    main()
