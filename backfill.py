# -*- coding: utf-8 -*-
"""Backfill the Brooks blog translation site with one year's history.

Usage: python3 backfill.py [YEAR] [--limit N] [--max-pages N]
Default YEAR is 2026.

- Walks the archive pages https://www.brookstradingcourse.com/blog/analysis/
  (page 2+ at .../page/N/) newest-first until it passes the target year.
- For every Trading Update in that year missing from site/articles.json,
  downloads the E-mini article, translates it (Google, no key) with the
  Brooks glossary fix, and appends it. Only the Chinese translation is
  stored (no English original), same as updater.py.
- Resumable: progress is saved after every article (articles.json is
  rewritten and the site rebuilt each time), so a killed run can just be
  restarted; already-done dates are skipped.
- While running, updater.py skips its own runs (backfill.running flag),
  so the two writers never clobber each other's articles.json.
- Run locally, e.g.: python3 backfill.py 2026 --limit 5
  (or trigger it manually from GitHub Actions with workflow_dispatch).
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from updater import (  # noqa: E402
    MONTHS, WEEKDAYS, extract_images, extract_text, extract_title, fetch,
    find_updates, split_sections, translate_paras,
)
from build import build  # noqa: E402

ARCHIVE_URL = "https://www.brookstradingcourse.com/blog/analysis/"
FLAG = os.path.join(HERE, "backfill.running")


def collect_missing(year, have, max_pages):
    """Return missing Trading Updates of `year`, oldest first."""
    missing = []
    year_start = "%04d-01-01" % year
    empty_pages = 0
    for page in range(1, max_pages + 1):
        url = ARCHIVE_URL if page == 1 else ARCHIVE_URL + "page/%d/" % page
        print("archive page %d: %s" % (page, url), flush=True)
        try:
            html = fetch(url)
        except Exception as e:  # noqa: BLE001
            print("  fetch failed:", e, flush=True)
            time.sleep(5)
            continue
        updates = find_updates(html)
        print("  found %d updates" % len(updates), flush=True)
        if not updates:
            empty_pages += 1
            if empty_pages >= 2:
                print("  two empty pages, stop", flush=True)
                break
            continue
        empty_pages = 0
        newest = max(u["date"] for u in updates)
        for u in updates:
            if u["date"][:4] == str(year) and u["date"] not in have:
                missing.append(u)
        if newest < year_start:
            print("  passed year %d, stop" % year, flush=True)
            break
        time.sleep(2)
    missing.sort(key=lambda u: u["date"])
    return missing


def translate_one(u):
    """Download + translate one update. Returns the article dict."""
    print("new:", u["date"], u["url"], flush=True)
    page = fetch(u["url"])
    lines = extract_text(page)
    sections_en = split_sections(lines)
    if not sections_en:
        print("  no sections, skip", flush=True)
        return None
    sections = []
    for s in sections_en:
        zh_paras = translate_paras(s["paras"])
        sections.append({"h_zh": s["h_zh"], "paras": zh_paras})
    title_en = extract_title(page)
    try:
        title_zh = translate_paras([title_en])[0] if title_en else ""
    except Exception:  # noqa: BLE001 - keep the English title, retry later
        title_zh = title_en
    return {
        "date": u["date"],
        "weekday": WEEKDAYS.get(u["weekday_en"], ""),
        "title_en": title_en,
        "title_zh": title_zh,
        "subtitle_zh": "",
        "url": u["url"],
        "images": extract_images(page),
        "sections": sections,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("year", nargs="?", type=int, default=2026)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-pages", type=int, default=100)
    args = ap.parse_args()

    site_dir = os.path.join(HERE, "site")
    data_path = os.path.join(HERE, "data", "articles.json")
    articles = []
    if os.path.exists(data_path):
        articles = json.load(open(data_path, encoding="utf-8"))
    have = {a["date"] for a in articles}
    print("have", len(articles), "articles", flush=True)

    open(FLAG, "w").write("running\n")
    try:
        saved_list = os.path.join(HERE, "missing2026.json")
        if os.path.exists(saved_list):
            # Saved archive walk: reuse it instead of re-walking ~58
            # archive pages on every chunk run. Filter by what is done.
            saved = json.load(open(saved_list, encoding="utf-8"))
            missing = [u for u in saved
                       if u["date"][:4] == str(args.year)
                       and u["date"] not in have]
            missing.sort(key=lambda u: u["date"])
            print("missing in %d (from saved list): %d"
                  % (args.year, len(missing)), flush=True)
        else:
            missing = collect_missing(args.year, have, args.max_pages)
            print("missing in %d: %d" % (args.year, len(missing)), flush=True)
        if args.limit:
            missing = missing[:args.limit]
            print("limit: first %d" % len(missing), flush=True)
        done = 0
        for u in missing:
            try:
                art = translate_one(u)
            except Exception as e:  # noqa: BLE001 - skip and continue
                print("  failed:", u["date"], e, flush=True)
                time.sleep(5)
                continue
            if art is None:
                continue
            articles.append(art)
            have.add(art["date"])
            build(articles, site_dir)
            done += 1
            print("done %d/%d: %s (total %d)" % (
                done, len(missing), art["date"], len(articles)), flush=True)
            time.sleep(2)
        print("backfill finished: +%d articles, total %d" % (done, len(articles)),
              flush=True)
    finally:
        if os.path.exists(FLAG):
            os.remove(FLAG)


if __name__ == "__main__":
    main()
