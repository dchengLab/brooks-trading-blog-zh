# -*- coding: utf-8 -*-
"""Daily updater for the Brooks blog translation site (runs in GitHub Actions).

- Fetches https://www.brookstradingcourse.com/blog/analysis/
- Finds Trading Update dates not yet in site/articles.json
- Downloads each day's E-mini analysis article, extracts the text,
  translates it with deep-translator (Google, no key) + Brooks glossary
  post-processing, appends to articles.json and rebuilds the site.
  Only the Chinese translation is stored (no English original).
- Idempotent: safe to run every few hours.
- Skips a run while backfill.py is running (backfill.running flag file),
  so the two writers never clobber each other's articles.json.
"""
import html as _html
import json
import os
import re
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ARCHIVE_URL = "https://www.brookstradingcourse.com/blog/analysis/"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
WEEKDAYS = {"Monday": "周一", "Tuesday": "周二", "Wednesday": "周三",
            "Thursday": "周四", "Friday": "周五", "Saturday": "周六", "Sunday": "周日"}
MONTHS = {"January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6,
          "July": 7, "August": 8, "September": 9, "October": 10, "November": 11, "December": 12}

# Frequent machine-translation mistakes -> Brooks terms
GLOSSARY_FIX = [
    ("牛市酒吧", "阳线"), ("熊市酒吧", "阴线"),
    ("牛栏", "阳线"), ("熊栏", "阴线"),
    ("公牛", "多头"), ("母熊", "空头"),
    ("第二条腿", "第二波"), ("第一条腿", "第一波"),
    ("销售真空", "抛售真空"), ("出售真空", "抛售真空"),
    ("交易范围", "交易区间"),
    ("轮交易数量", "整数关口"), ("轮数", "整数关口"), ("轮次", "整数关口"), ("整数", "整数关口"),
    ("牛市反转柱", "多头反转 K 线"), ("熊市反转柱", "空头反转 K 线"),
    ("上涨反转柱", "多头反转 K 线"), ("下跌反转柱", "空头反转 K 线"),
    ("牛市柱", "阳线"), ("熊市柱", "阴线"),
    ("反转柱", "反转 K 线"), ("信号柱", "信号 K 线"), ("入场柱", "入场 K 线"),
]

# Fallback engines (translators package, no key) tried in order when the
# free Google endpoint is rate-limited, which happens on every GitHub
# Actions run because the runners share egress IPs.
FALLBACK_ENGINES = ["caiyun", "alibaba", "youdao", "sogou"]


def _translate_fallback(paras_en):
    import translators as ts
    last = None
    for eng in FALLBACK_ENGINES:
        try:
            out = []
            for p in paras_en:
                zh = None
                for attempt in range(3):
                    try:
                        zh = ts.translate_text(p, translator=eng,
                                               from_language="en", to_language="zh")
                        break
                    except Exception as e:  # noqa: BLE001
                        last = e
                        time.sleep(3 * (attempt + 1))
                if not zh:
                    raise RuntimeError("%s failed: %s" % (eng, last))
                out.append(zh)
                time.sleep(0.8)
            print("  translated with fallback engine:", eng, flush=True)
            return out
        except Exception as e:  # noqa: BLE001
            last = e
            print("  fallback engine %s failed: %s" % (eng, e), flush=True)
    raise RuntimeError("all translation engines failed: %s" % last)


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="ignore")


def entry_body(page_html):
    """Raw HTML of the article body (entry-content div), or ''."""
    m = re.search(
        r'<div[^>]*class="[^"]*(entry-content|post-content|article-content)[^"]*"[^>]*>(.*?)</div>\s*<footer',
        page_html, re.S)
    if not m:
        m = re.search(r"<article[^>]*>(.*?)</article>", page_html, re.S)
    if not m:
        return ""
    return m.group(2) if m.lastindex and m.lastindex >= 2 else m.group(1)


def full_size_url(src, srcset):
    """Largest srcset URL, else src with the -WxH thumbnail suffix stripped."""
    best = ""
    best_w = 0
    if srcset:
        for part in srcset.split(","):
            bits = part.strip().split()
            if len(bits) == 2 and bits[1].endswith("w"):
                try:
                    w = int(bits[1][:-1])
                except ValueError:
                    continue
                if w > best_w:
                    best_w, best = w, bits[0]
    if best:
        return best
    return re.sub(r"-\d+x\d+(\.[a-zA-Z]+)$", r"\1", src or "")


def extract_images(page_html):
    """Chart images of the article, hotlinked to the original site.

    Walks the entry body in order, tracking the current heading. Only
    the two E-mini chart images are kept: today's 5-min chart (under
    "Summary of today's ...") and yesterday's setups chart (under
    "... E-mini setups"). The end-of-day video thumbnail and any
    non-chart images (flags, calendar, disclosures) are skipped.
    Images are NOT downloaded: the returned src is the original
    brookstradingcourse.com URL (full size), so the site stays small
    and the charts always come from the source. Returns a list of
    {"src", "alt", "heading"} in page order.
    """
    body = entry_body(page_html)
    images = []
    heading = ""
    for m in re.finditer(r"<h[23][^>]*>(.*?)</h[23]>|<img[^>]*>", body, re.S):
        tag = m.group(0)
        if tag.startswith("<h"):
            heading = _html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
            continue
        cls = re.search(r'class="([^"]*)"', tag)
        if not cls or "wp-image" not in cls.group(1):
            continue
        src_m = re.search(r'src="([^"]+)"', tag)
        alt_m = re.search(r'alt="([^"]*)"', tag)
        ss_m = re.search(r'srcset="([^"]+)"', tag)
        src = src_m.group(1) if src_m else ""
        alt = _html.unescape(alt_m.group(1)) if alt_m else ""
        if ("YouTube Thumbnail" in alt or "EOD Review" in alt
                or "End-of-Day-Review" in src or "EOD-Review" in src
                or "video review" in heading.lower()):
            continue
        if not src.startswith("https://www.brookstradingcourse.com/"):
            continue
        images.append({"src": full_size_url(src, ss_m.group(1) if ss_m else ""),
                       "alt": alt, "heading": heading})
    return images


def extract_title(page_html):
    """Original article title, from <h1> (fallback: <title> minus suffix)."""
    m = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, re.S)
    if m:
        t = _html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        if t:
            return t
    m = re.search(r"<title>(.*?)</title>", page_html, re.S)
    if m:
        return _html.unescape(m.group(1)).split("|")[0].strip()
    return ""


def extract_text(page_html):
    body = entry_body(page_html)
    body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", body, flags=re.S)
    # Block tags become line breaks; inline tags (<em>, <a>, <strong>...)
    # are removed without a break, so a heading or bullet that contains
    # inline markup stays one line instead of fragmenting at every link.
    body = re.sub(r"</?(p|div|h[1-6]|li|ul|ol|tr|table|br|hr)[^>]*>", "\n", body)
    body = re.sub(r"<[^>]+>", "", body)
    body = _html.unescape(body)
    return [l.strip() for l in body.split("\n") if l.strip()]


def translate_paras(paras_en):
    """Translate a section's paragraphs to Chinese.

    Batch first (one request per section instead of one per paragraph:
    the free Google endpoint rate-limits per request, and per-paragraph
    calls get throttled hard on a shared egress IP). Retries use growing
    backoff. If translation still fails, raise: the caller skips the
    article so it is retried on a later run. Never silently keep the
    English original as the "translation".
    """
    from deep_translator import GoogleTranslator
    tr = GoogleTranslator(source="en", target="zh-CN")
    out = None
    last_err = None
    for attempt in range(2):
        try:
            out = tr.translate_batch(paras_en)
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
            print("translate batch retry %d: %s" % (attempt, e), flush=True)
            time.sleep(10 * (attempt + 1))
    if (not out or len(out) != len(paras_en)) and last_err is not None \
            and "too many requests" in str(last_err).lower():
        # Rate-limited, not a bad batch: per-paragraph retries would each
        # hit the same 429 and burn minutes per paragraph. Fail fast so
        # the caller skips this article and a later run retries it.
        # Fall back to other free engines instead of skipping the article.
        print("  google rate-limited, using fallback engines", flush=True)
        out = _translate_fallback(paras_en)
    if not out or len(out) != len(paras_en):
        out = []
        for p in paras_en:
            zh = None
            for attempt in range(5):
                try:
                    zh = tr.translate(p)
                    break
                except Exception as e:  # noqa: BLE001
                    print("translate retry %d: %s" % (attempt, e), flush=True)
                    time.sleep(10 * (attempt + 1))
            if zh is None:
                raise RuntimeError("translation failed after retries")
            out.append(zh)
            time.sleep(1.5)
    fixed = []
    for zh in out:
        for bad, good in GLOSSARY_FIX:
            zh = zh.replace(bad, good)
        fixed.append(zh)
    return fixed


def split_sections(lines):
    """Split article lines into the two standard sections.

    Daily articles: "E-mini daily chart" / "E-mini 5-minute chart".
    Weekend reports: "The Weekly S&P 500 E-mini chart" /
    "The Daily S&P 500 E-mini chart".
    """
    sections = []
    cur = None
    for line in lines:
        low = line.lower()
        if low.startswith("e-mini daily chart"):
            cur = {"h_en": "E-mini daily chart", "h_zh": "E-mini 日线图", "paras": []}
            sections.append(cur)
            continue
        if low.startswith("e-mini 5-minute chart"):
            cur = {"h_en": "E-mini 5-minute chart and what to expect today",
                   "h_zh": "E-mini 5 分钟图及今日展望", "paras": []}
            sections.append(cur)
            continue
        if "weekly" in low and "e-mini chart" in low:
            cur = {"h_en": "The Weekly S&P 500 E-mini chart", "h_zh": "E-mini 周线图", "paras": []}
            sections.append(cur)
            continue
        if "daily" in low and "e-mini chart" in low:
            cur = {"h_en": "The Daily S&P 500 E-mini chart", "h_zh": "E-mini 日线图", "paras": []}
            sections.append(cur)
            continue
        if "monthly" in low and "e-mini chart" in low:
            # Some weekend reports lead with a monthly chart instead of
            # the daily one (Monthly + Weekly instead of Weekly + Daily).
            cur = {"h_en": "The Monthly E-mini chart", "h_zh": "E-mini 月线图", "paras": []}
            sections.append(cur)
            continue
        if low.startswith(("yesterday", "e-mini end of day", "trading room",
                           "charts use", "trustpilot", "see the", "weekly update")):
            cur = None
            continue
        if cur is not None and line and not line.startswith("Trading Update:"):
            cur["paras"].append(line)
    return [s for s in sections if s["paras"]]


def find_updates(archive_html):
    """Return [{date, weekday_en, url}] for Trading Update days."""
    found = []
    for m in re.finditer(
            r"Trading Update: (Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) "
            r"(January|February|March|April|May|June|July|August|September|October|November|December) "
            r"(\d+), (\d{4})", archive_html):
        wd, mon, day, year = m.groups()
        date = "%04d-%02d-%02d" % (int(year), MONTHS[mon], int(day))
        window = archive_html[max(0, m.start() - 4000):m.start()]
        links = re.findall(r'href="(https://www\.brookstradingcourse\.com/analysis/[^"#]+/)"', window)
        if not links:
            continue
        found.append({"date": date, "weekday_en": wd, "url": links[-1]})
    return found


def find_weekend_updates(archive_html):
    """Return [{date, weekday_en, url}] for S&P 500 E-mini weekend reports.

    Weekend reports share the same archive page but have no
    "Trading Update:" line. They are the <article> entries whose
    excerpt starts with "Market Overview: S&P 500 E-mini Futures".
    Date comes from the entry's <time datetime>.
    """
    import datetime
    found = []
    for m in re.finditer(r'<article class="post-[^"]*"[^>]*>(.*?)</article>',
                         archive_html, re.S):
        block = m.group(1)
        tm = re.search(r'datetime="(\d{4}-\d{2}-\d{2})', block)
        lm = re.search(
            r'<a class="entry-title-link"[^>]*href="(https://www\.brookstradingcourse\.com/analysis/[^"#]+/)"',
            block)
        if not tm or not lm:
            continue
        text = _html.unescape(re.sub(r"<[^>]+>", " ", block))
        text = re.sub(r"\s+", " ", text)
        if "Market Overview: S&P 500 E-mini Futures" not in text:
            continue
        date = tm.group(1)
        wd = datetime.date.fromisoformat(date).strftime("%A")
        found.append({"date": date, "weekday_en": wd, "url": lm.group(1)})
    return found


def main():
    from build import build
    if os.path.exists(os.path.join(HERE, "backfill.running")):
        print("backfill running, skip this run", flush=True)
        return
    site_dir = os.path.join(HERE, "site")
    data_path = os.path.join(HERE, "data", "articles.json")
    articles = []
    if os.path.exists(data_path):
        articles = json.load(open(data_path, encoding="utf-8"))
    have = {a["date"] for a in articles}
    print("have", len(articles), "articles", flush=True)
    # Page 1 only lists the latest ~5 posts; read page 2 as well so days
    # missed by failed runs do not roll off before they are retried.
    archive = fetch(ARCHIVE_URL)
    try:
        archive += fetch(ARCHIVE_URL + "page/2/")
    except Exception as e:  # noqa: BLE001
        print("archive page 2 failed:", e, flush=True)
    updates = find_updates(archive)
    print("found updates:", [(u["date"], u["url"]) for u in updates], flush=True)
    weekend = find_weekend_updates(archive)
    print("found weekend:", [(u["date"], u["url"]) for u in weekend], flush=True)
    added = 0
    for u, kind in ([(u, "") for u in sorted(updates, key=lambda x: x["date"])] +
                    [(u, "weekend") for u in sorted(weekend, key=lambda x: x["date"])]):
        if u["date"] in have:
            continue
        print("new:", u["date"], kind or "daily", u["url"], flush=True)
        try:
            page = fetch(u["url"])
            lines = extract_text(page)
            sections_en = split_sections(lines)
        except Exception as e:  # noqa: BLE001 - skip, retry next run
            print("  fetch failed:", e, flush=True)
            continue
        if not sections_en:
            print("  no sections, skip", flush=True)
            continue
        sections = []
        try:
            for s in sections_en:
                zh_paras = translate_paras(s["paras"])
                sections.append({"h_zh": s["h_zh"], "paras": zh_paras})
        except Exception as e:  # noqa: BLE001 - skip, retry next run
            print("  translate failed:", e, flush=True)
            continue
        title_en = extract_title(page)
        try:
            title_zh = translate_paras([title_en])[0] if title_en else ""
        except Exception:  # noqa: BLE001 - keep the English title, retry later
            title_zh = title_en
        articles.append({
            "date": u["date"],
            "weekday": WEEKDAYS.get(u["weekday_en"], ""),
            "kind": kind,
            "title_en": title_en,
            "title_zh": title_zh,
            "subtitle_zh": "",
            "url": u["url"],
            "images": extract_images(page),
            "sections": sections,
        })
        added += 1
        have.add(u["date"])
    if added:
        # Persist to data/articles.json (the source of truth build.py and the
        # workflow's commit step read); otherwise new articles are lost.
        with open(data_path, "w", encoding="utf-8") as f:
            json.dump(articles, f, ensure_ascii=False, indent=1)
        build(articles, site_dir)
        print("added", added, "articles, site rebuilt", flush=True)
    else:
        print("nothing new", flush=True)
    pending = sorted({u["date"] for u in updates + weekend} - have)
    if pending:
        print("::warning::untranslated articles still pending: %s" % ", ".join(pending), flush=True)


if __name__ == "__main__":
    main()
