# -*- coding: utf-8 -*-
"""Build the Brooks daily blog translation site (static HTML, Chinese only).

Usage: python3 build.py
Reads data/articles.json (the single source of truth, Chinese only),
writes site/ (index.html + one page per article + site/articles.json).

Chinese only: no English original text is rendered or stored.
articles.json keeps date / weekday / title_zh / url / sections with
Chinese paragraphs only. Paragraphs are accepted as plain zh strings
or as old (en, zh) pairs (pair form is normalised to zh).
"""
import html as _html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

CSS = """*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;background:#f6f7f9;color:#1a1a1a;line-height:1.75}header{background:#12233d;color:#fff;padding:28px 18px 22px}header h1{margin:0;font-size:22px}header p{margin:6px 0 0;color:#b9c6d8;font-size:14px}.wrap{max-width:760px;margin:0 auto;padding:18px}.card{display:block;background:#fff;border:1px solid #e3e6ea;border-radius:12px;padding:16px 18px;margin:0 0 14px;text-decoration:none;color:inherit}.card:hover{border-color:#2f6fed}.date{color:#2f6fed;font-size:13px;font-weight:700}.card h2{margin:4px 0;font-size:18px;line-height:1.4}.card p.ex{color:#444;font-size:14px;margin:8px 0 0}article{background:#fff;border:1px solid #e3e6ea;border-radius:12px;padding:20px}.back{color:#2f6fed;text-decoration:none;font-size:14px}h2.sec{font-size:17px;border-left:4px solid #2f6fed;padding-left:10px;margin:26px 0 8px}p.zh{margin:8px 0}figure{margin:18px 0}figure img{max-width:100%;height:auto;display:block;border:1px solid #e3e6ea;border-radius:8px}figcaption{font-size:13px;color:#666;margin-top:6px}.orig{margin-top:22px;font-size:13px;color:#666}.orig a{color:#2f6fed}footer{color:#888;font-size:12px;text-align:center;padding:22px 12px 30px}.note{background:#fff8e6;border:1px solid #f0d9a0;border-radius:10px;padding:12px 14px;font-size:13px;color:#6b5a1e;margin:0 0 14px}.month{font-size:19px;font-weight:700;margin:26px 0 10px;padding-bottom:6px;border-bottom:2px solid #12233d}.month .count{color:#888;font-size:13px;font-weight:400}.ymnav{margin:2px 0 4px}.ymnav a{display:inline-block;color:#2f6fed;text-decoration:none;font-size:14px;margin:0 14px 6px 0}"""

NOTE = ("本站仅供个人学习使用。文章原文版权归 Brooks Trading Course 所有，"
        "翻译仅为方便阅读；每篇均附原文链接，请支持原作者。文中观点不构成投资建议。")


def esc(s):
    return _html.escape(s or "")


def article_filename(a):
    return a["date"] + ".html"


def display_title(a):
    """Card / page title: date + translated original title.

    Old articles whose title_zh is still the generated
    "交易更新：..." form are shown as-is. Weekend reports get a
    【周末】 prefix so they stand apart from the daily updates.
    """
    t = a.get("title_zh", "")
    prefix = "【周末】" if a.get("kind") == "weekend" else ""
    if not t or t.startswith("交易更新："):
        return prefix + t
    return "%s%d月%d日 %s · %s" % (
        prefix, int(a["date"][5:7]), int(a["date"][8:10]),
        a.get("weekday", ""), t)


def zh_paras(section):
    """Return the section's paragraphs as Chinese strings only."""
    out = []
    for p in section.get("paras") or []:
        if isinstance(p, (list, tuple)):
            out.append(p[1] if len(p) > 1 else p[0])
        else:
            out.append(p)
    return out


def strip_article(a):
    """Chinese-only copy of an article dict for articles.json."""
    return {
        "date": a["date"],
        "weekday": a.get("weekday", ""),
        "kind": a.get("kind", ""),
        "title_en": a.get("title_en", ""),
        "title_zh": a.get("title_zh", ""),
        "subtitle_zh": a.get("subtitle_zh", ""),
        "url": a.get("url", ""),
        "images": a.get("images", []),
        "sections": [
            {"h_zh": s.get("h_zh", ""), "paras": zh_paras(s)}
            for s in a.get("sections") or []
        ],
    }


def build(articles, out_dir):
    articles = sorted(articles, key=lambda a: a["date"], reverse=True)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "style.css"), "w", encoding="utf-8") as f:
        f.write(CSS)
    # group by year-month, newest first
    months = {}
    for a in articles:
        months.setdefault(a["date"][:7], []).append(a)
    month_keys = sorted(months, reverse=True)

    def card_html(a):
        first_zh = ""
        if a["sections"]:
            ps = zh_paras(a["sections"][0])
            if ps:
                first_zh = ps[0]
        return (
            '<a class="card" href="{fn}">'
            "<h2>{t}</h2>"
            "<p class=\"ex\">{ex}</p></a>".format(
                fn=article_filename(a),
                t=esc(display_title(a)), ex=esc(first_zh))
        )

    def month_label(ym):
        return "%d年%d月" % (int(ym[:4]), int(ym[5:7]))

    def month_file(ym):
        return ym + ".html"

    def page_shell(title, body):
        return (
            "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>" + title + "</title>"
            "<link rel=\"stylesheet\" href=\"style.css\"></head><body>"
            "<header><div class=\"wrap\" style=\"padding:0\">"
            "<h1>Brooks 交易分析 · 中文整理</h1>"
            "<p>Brooks Trading Course 交易分析 · 整理翻译 · 每天更新</p>"
            "</div></header><div class=\"wrap\">" + body +
            "</div><footer>原文：brookstradingcourse.com · 仅供个人学习</footer>"
            "</body></html>"
        )

    # index: year-month sections, newest first
    nav = "<div class=\"ymnav\">" + "".join(
        '<a href="#ym-{ym}">{lab}（{n}篇）</a>'.format(
            ym=ym, lab=month_label(ym), n=len(months[ym]))
        for ym in month_keys) + "</div>"
    sections_html = []
    for ym in month_keys:
        cards = "\n".join(card_html(a) for a in months[ym])
        sections_html.append(
            '<h2 class="month" id="ym-{ym}">{lab} '
            '<span class="count">{n} 篇</span></h2>'.format(
                ym=ym, lab=month_label(ym), n=len(months[ym])) + "\n" + cards)
    index = page_shell("Brooks 交易分析 · 中文整理",
                       "<div class=\"note\">" + NOTE + "</div>" + nav +
                       "\n".join(sections_html))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(index)
    # one archive page per month
    for ym in month_keys:
        cards = "\n".join(card_html(a) for a in months[ym])
        mpage = page_shell(month_label(ym) + " · Brooks 中文整理",
                           "<a class=\"back\" href=\"index.html\">← 返回首页</a>"
                           '<h2 class="month">{lab} '
                           '<span class="count">{n} 篇</span></h2>'.format(
                               lab=month_label(ym), n=len(months[ym])) +
                           "\n" + cards)
        with open(os.path.join(out_dir, month_file(ym)), "w", encoding="utf-8") as f:
            f.write(mpage)
    def figure_html(im):
        # Hotlinked chart from the original site (not downloaded).
        return ('<figure><img src="{src}" alt="{alt}" loading="lazy">'
                '<figcaption>{cap}</figcaption></figure>').format(
                    src=esc(im.get("src", "")), alt=esc(im.get("alt", "")),
                    cap=esc(im.get("alt", "")))

    # article pages (Chinese only)
    for a in articles:
        secs = []
        imgs = a.get("images") or []
        used = set()
        for s in a["sections"]:
            paras_zh = "".join(
                "<p class=\"zh\">" + esc(zh) + "</p>" for zh in zh_paras(s))
            sec_html = (
                "<h2 class=\"sec\">{zh}</h2>{zhp}".format(
                    zh=esc(s["h_zh"]), zhp=paras_zh)
            )
            # Weekend reports: each chart image belongs to its section
            # (weekly chart after the weekly section, daily chart after
            # the daily section). Match by heading keyword.
            hzh = s["h_zh"]
            for idx, im in enumerate(imgs):
                if idx in used:
                    continue
                hd = (im.get("heading") or "").lower()
                if ("weekly" in hd and "周线" in hzh) or \
                        ("daily" in hd and "日线" in hzh) or \
                        ("monthly" in hd and "月线" in hzh):
                    sec_html += figure_html(im)
                    used.add(idx)
            secs.append(sec_html)
        # Images: today's 5-min chart (Summary heading) goes right after
        # the title, before the text; the setups chart goes after the
        # text under a Chinese heading. Anything else goes at the end.
        # (Images already placed after a weekend section are excluded.)
        rest = [i for idx, i in enumerate(imgs) if idx not in used]
        top_imgs = [i for i in rest if "summary" in (i.get("heading") or "").lower()]
        setup_imgs = [i for i in rest if "setup" in (i.get("heading") or "").lower()]
        other_imgs = [i for i in rest if i not in top_imgs and i not in setup_imgs]
        top_html = "".join(figure_html(i) for i in top_imgs)
        setup_html = ""
        if setup_imgs:
            setup_html = ('<h2 class="sec">昨天的交易 setups</h2>' +
                          "".join(figure_html(i) for i in setup_imgs))
        other_html = "".join(figure_html(i) for i in other_imgs)
        page = (
            "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>{t} · Brooks 中文整理</title>"
            "<link rel=\"stylesheet\" href=\"style.css\"></head><body>"
            "<header><div class=\"wrap\" style=\"padding:0\">"
            "<h1>Brooks 交易分析 · 中文整理</h1>"
            "</div></header><div class=\"wrap\">"
            "<a class=\"back\" href=\"{mfile}\">← 返回 {mlab}</a>"
            "<article>"
            "<h2 style=\"margin:6px 0\">{t}</h2>"
            "{top}"
            "{secs}"
            "{setup}{other}"
            "<div class=\"orig\">原文链接：<a href=\"{url}\" target=\"_blank\" rel=\"noopener\">{url}</a>"
            "<br>作者：Al Brooks / Brooks Trading Course</div>"
            "</article></div><footer>原文：brookstradingcourse.com · 仅供个人学习</footer>"
            "</body></html>".format(
                t=esc(display_title(a)),
                top=top_html, secs="\n".join(secs),
                setup=setup_html, other=other_html, url=esc(a["url"]),
                mfile=month_file(a["date"][:7]), mlab=month_label(a["date"][:7]))
        )
        with open(os.path.join(out_dir, article_filename(a)), "w", encoding="utf-8") as f:
            f.write(page)
    stripped = [strip_article(a) for a in articles]
    with open(os.path.join(out_dir, "articles.json"), "w", encoding="utf-8") as f:
        json.dump(stripped, f, ensure_ascii=False, indent=1)
    return [article_filename(a) for a in articles]


def main():
    with open(os.path.join(HERE, "data", "articles.json"), encoding="utf-8") as f:
        articles = json.load(f)
    out = os.path.join(HERE, "site")
    files = build(articles, out)
    print("built", len(files), "articles ->", out)
    for fn in files:
        print(" ", fn)


if __name__ == "__main__":
    main()
