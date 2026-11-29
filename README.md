# Brooks 每日交易更新 · 中文整理

Brooks Trading Course 每日博客（E-mini 交易更新）的中文整理翻译站。

在线地址：https://dchenglab.github.io/brooks-trading-blog-zh/

## 内容

- 每天一篇 E-mini 交易更新，日线图 + 5 分钟图及今日展望
- 纯中文正文，不保留英文原文；每篇附原文链接
- 首页按年月分组，文章页可返回当月归档

## 数据来源

- 原文：https://www.brookstradingcourse.com/blog/analysis/
- 原文版权归 Brooks Trading Course 所有，本站仅供个人学习，文中观点不构成投资建议

## 本地运行

```bash
python3 build.py          # 从 data/articles.json 生成 site/
python3 updater.py        # 抓取最新文章、翻译、重建（需 pip install deep-translator）
python3 backfill.py 2026 --limit 5   # 回填 2026 年历史文章，可断点续跑
```

## 自动更新

`.github/workflows/daily.yml` 每天北京时间 00:30 自动运行：抓取新文章 → 翻译（Google 免费接口，失败则跳过、下次再试，绝不把英文当翻译存入）→ 重建 → 提交数据 → 发布到 GitHub Pages。

## 结构

- `data/articles.json`：唯一的文章数据源（纯中文）
- `build.py`：生成静态站 `site/`（首页、月归档、文章页）
- `updater.py`：每日更新；`backfill.py`：历史回填
- `site/` 是生成物，不提交，由 Actions 构建后发布
