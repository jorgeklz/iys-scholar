"""Publish the figures of the journal's statistics page (stdlib only)."""
import html
import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlencode

from update_most_viewed import BASE, ECUADOR, open_url, sign_in

OUTPUT = Path(__file__).parent / "docs" / "statistics.json"
FIRST_YEAR, YEARS_SHOWN = 2024, 4
NONE = "—"
# The Reviewers page lists the last three years only; older totals stay as last published
EARLIER_REVIEWERS = {2024: ["13", "46%"]}


def half_up(value: float) -> str:
    return str(int(value + 0.5))


def editorial_stats(opener, year: int, yesterday: date) -> dict:
    """OJS editorial activity of one year; empty until the year has a finished day."""
    start = date(year, 1, 1)
    if start > yesterday:
        return {}
    query = urlencode({"dateStart": start, "dateEnd": min(date(year, 12, 31), yesterday)})
    items = json.loads(open_url(opener, f"{BASE}/api/v1/stats/editorial?{query}"))
    return {item["key"].split(".")[-1]: item["value"] for item in items}


def issues_by_year(opener) -> dict[int, list[str]]:
    """Address of every published issue, grouped by the year in its title."""
    pages, page = [], 1
    while True:
        archive = open_url(opener, f"{BASE}/issue/archive" + (f"/{page}" if page > 1 else ""))
        pages.append(archive)
        if f"/issue/archive/{page + 1}\"" not in archive:
            break
        page += 1
    issues: dict[int, list[str]] = {}
    for url, title in re.findall(r'<a class="title" href="([^"]+/issue/view/\d+)">(.*?)</a>', "".join(pages), re.S):
        year = re.search(r"\((\d{4})\)", html.unescape(title))
        if year:
            issues.setdefault(int(year.group(1)), []).append(url)
    if not issues:
        raise ValueError("No issues found in the archive")
    return issues


def article_urls(opener, issue_url: str) -> list[str]:
    page = open_url(opener, issue_url)
    return sorted(set(re.findall(r'class="title">\s*<a[^>]*href="([^"]+/article/view/\d+)"', page)))


def days_to_publication(opener, url: str, accepted: dict) -> int | None:
    """Days from acceptance to online publication, as the article page shows them."""
    article_id = url.rsplit("/", 1)[-1]
    published = re.search(r'item published">.*?(\d{4}-\d\d-\d\d)', open_url(opener, url), re.S)
    if article_id not in accepted or not published:
        return None
    return (date.fromisoformat(published.group(1)) - date.fromisoformat(accepted[article_id][1])).days


def reviewers_by_year(opener) -> dict[int, list[str]]:
    """Totals stated on the public Reviewers page."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", open_url(opener, f"{BASE}/reviewers-list")))
    found = re.findall(r"Total reviewers in (\d{4}):\s*(\d+).*?Foreign-affiliated:\s*\d+\s*\((\d+%)\)", text)
    if not found:
        raise ValueError("No reviewer totals found")
    return {int(year): [total, share] for year, total, share in found}


def build_tables(opener, previous: list) -> list[list[list[str]]]:
    today = datetime.now(ECUADOR).date()
    years = range(today.year, max(FIRST_YEAR, today.year - YEARS_SHOWN + 1) - 1, -1)
    # The article page script holds {id: [received, accepted]}
    accepted = json.loads(re.search(r"var dates = (\{.*?\});", open_url(opener, f"{BASE}/about")).group(1))
    issues = issues_by_year(opener)
    saved = {int(row[0]): row[1:] for row in previous[3] if row[1] != "0"} if previous else {}
    reviewers = {**EARLIER_REVIEWERS, **saved, **reviewers_by_year(opener)}
    activity, times, published, peers = [], [], [], []
    for year in years:
        stats = editorial_stats(opener, year, today - timedelta(days=1))
        got = {key: stats.get(key, 0) for key in
               ("submissionsReceived", "submissionsAccepted", "submissionsDeclined", "daysToDecision")}
        decided = got["submissionsAccepted"] + got["submissionsDeclined"]
        rate = half_up(100 * got["submissionsAccepted"] / decided) + "%" if decided else NONE
        urls = [url for issue in issues.get(year, []) for url in article_urls(opener, issue)]
        waits = [days for days in (days_to_publication(opener, url, accepted) for url in urls) if days is not None]
        activity.append([str(year), str(got["submissionsReceived"]), str(got["submissionsAccepted"]),
                         str(got["submissionsDeclined"]), rate])
        times.append([str(year), str(got["daysToDecision"]) if got["daysToDecision"] > 0 else NONE,
                      half_up(sum(waits) / len(waits)) if waits else NONE])
        published.append([str(year), str(len(issues.get(year, []))), str(len(urls))])
        peers.append([str(year), *reviewers.get(year, ["0", NONE])])
    return [activity, times, published, peers]


def main() -> None:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    sign_in(opener, os.environ["OJS_USER"], os.environ["OJS_PASSWORD"])
    # Any failure raises before writing, so the last good figures stay online
    previous = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    tables = build_tables(opener, previous.get("tables", []))
    for row in tables:
        print(row)
    if previous.get("tables") == tables:
        return  # the date shown on the page is the day the figures last changed
    record = {"updated": f"{datetime.now(ECUADOR):%d/%m/%Y}", "tables": tables}
    OUTPUT.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
