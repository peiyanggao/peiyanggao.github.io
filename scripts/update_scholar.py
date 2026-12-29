#!/usr/bin/env python3
"""Check the public Scholar profile and optionally refresh Selected Publications."""
import argparse
import datetime as dt
import html
from pathlib import Path
import re
import subprocess
from urllib.parse import parse_qs, urlsplit


HOME_PAGE = Path(__file__).resolve().parents[1] / "_pages/about.md"
PROFILE = "We2C960AAAAJ"
BEIJING = dt.timezone(dt.timedelta(hours=8))
ENTRY = re.compile(
    r"^\*\*\[(?P<title>.+?)\]\(/publication/[^\n]+\n[^\n]+\n"
    r"\[Google Scholar citations: \*\*(?P<count>[\d,]+)\*\*\]"
    r"\((?P<link>https://scholar\.google\.com(?:\.hk)?/scholar\?[^)]+)\)"
    r" \(as of (?P<date>[^)]+)\)", re.M
)


def clusters(url):
    ids = parse_qs(urlsplit(html.unescape(url)).query).get("cites", [])
    if len(ids) != 1 or not re.fullmatch(r"\d+(?:,\d+)*", ids[0]):
        raise ValueError("Missing or invalid Scholar cluster IDs")
    return frozenset(ids[0].split(","))


def read_profile():
    url = f"https://scholar.google.com/citations?user={PROFILE}&hl=en&pagesize=100"
    raw = subprocess.check_output(
        ["curl", "-fsSL", "--max-time", "35", "-H", "Cache-Control: no-cache", url]
    )
    charset = re.search(rb"charset=([a-zA-Z0-9_-]+)", raw[:4096], re.I)
    page = raw.decode(charset[1].decode() if charset else "utf-8", errors="replace")
    if 'id="gsc_prf_in">Pei-Yang Gao<' not in page:
        raise ValueError("Could not verify the Scholar profile")
    return re.findall(r'<tr class="gsc_a_tr".*?</tr>', page, re.S)


def paper_count(entry, rows):
    matches = []
    for row in rows:
        title = re.search(r'class="gsc_a_at">([^<]+)</a>', row)
        if not title or html.unescape(title[1]).strip() != entry["title"]:
            continue
        link = re.search(r'<a href="([^"]+)" class="gsc_a_ac[^"]*">([\d,]+)</a>', row)
        if (f"citation_for_view={PROFILE}:" not in row or not link
                or clusters(link[1]) != clusters(entry["link"])):
            raise ValueError("Verify Scholar identity and citation link for " + entry["title"])
        matches.append(int(link[2].replace(",", "")))
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous Scholar record for " + entry["title"])
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Apply both verified counts and dates")
    args = parser.parse_args()
    original = HOME_PAGE.read_text(encoding="utf-8")
    entries = list(ENTRY.finditer(original))
    if len(entries) != 2 or len({e["title"] for e in entries}) != 2:
        raise ValueError("Expected two distinct selected publications")
    rows = read_profile()
    today = dt.datetime.now(BEIJING).date()
    stamp = f"{today:%B} {today.day}, {today.year}"
    print(f"Google Scholar | {stamp}")
    changes = []
    for entry in entries:
        count = paper_count(entry, rows)
        if dt.datetime.strptime(entry["date"], "%B %d, %Y").date() > today:
            raise ValueError("Homepage verification date is in the future")
        print(f"{entry['title']}: {entry['count']} -> {count}")
        changes.extend([(*entry.span("count"), str(count)), (*entry.span("date"), stamp)])
    updated = original
    for start, end, value in reversed(changes):
        updated = updated[:start] + value + updated[end:]
    if args.write and original != updated:
        if HOME_PAGE.read_text(encoding="utf-8") != original:
            raise ValueError("Homepage changed during lookup. Review before retrying.")
        HOME_PAGE.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Scholar refresh failed: {exc}")
