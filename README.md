# taste-wrapped

A monthly roast of what you listened to and watched.

每月 1 号，你自己的 Claude 把你上个月听的歌和看的片写成一份月报：看起来是平淡的总结，读起来处处是观察。

> 开发中。阶段 0 到 5 已完成：每天抓 ListenBrainz 听歌记录和 Letterboxd 观影日记，每月 1 号算好统计和事实清单；你的 Claude 每月定时写月报、用 Gmail 发出、存回仓库；每月还有一份手机上能上下滑动的幻灯片，链接附在邮件里。

## 怎么分工

**GitHub 只管数据，你的 Claude 负责写和发。** 两边不直接通信，你的仓库是中转站：

| 环节 | 谁来做 | 什么时候 | 做什么 |
| --- | --- | --- | --- |
| 每日抓取 `collect.yml` | GitHub Actions | 每天一次 | 抓新记录，去重后追加进当月文件；有新数据才提交 |
| 月度统计 `report.yml` | GitHub Actions | 每月 1 号早上（按你的时区） | 补抓一次，算好上月统计，写模板版报告，提交到仓库 |
| 幻灯片 `pages.yml` | GitHub Actions | 统计算好后、月报存回仓库后 | 用统计和月报生成手机幻灯片，部署到 Pages |
| 每月写报告 | 你自己的 Claude（定时任务） | 每月 1 号，统计之后 | 读事实清单和写作风格，写月报，用你连好的 Gmail 发给你，把月报存回仓库 |
| 重写、调语气、问数据 | 你自己的 Claude（随时对话） | 你想改的时候 | 比如「把 11 月重写一遍，犀利一点」 |

这样分的好处：

- 数字都由代码算，Claude 只能引用算好的数字，不会编。
- GitHub 里不放 Claude 令牌，不需要 API key，也不需要任何第三方发信服务或邮箱密码。仓库 Secrets 里最多只有一个可选的 `TMDB_API_KEY`。
- 你的 Claude 哪天没跑成，数据照常收集，仓库里也有模板版报告，下次运行会补发。

需要：Claude Pro 或以上（能用定时任务、能连 Gmail；私有仓库还要连 GitHub）、GitHub 账号、ListenBrainz 已连 Spotify、Letterboxd 主页公开。

## 现在已经能做的

- `collect.yml` 每天跑一次 `taste-wrapped collect`：把本月和上月的新听歌记录追加到 `data/listens/YYYY-MM.jsonl`；读 Letterboxd 主页 RSS，把新日记条目按观看日期追加到 `data/films/YYYY-MM.jsonl`；配了 `TMDB_API_KEY` 就补类型、导演、片长、国家，缓存在 `data/tmdb/movies.json`。有新数据才提交。
- `report.yml` 在月初每小时醒一次，由 `taste-wrapped due` 按 `config.yaml` 的时区判断是不是到了 1 号 `report.hour` 点；到了就补抓一次，写 `data/stats/YYYY-MM.json`、事实清单 `reports/YYYY-MM/facts.md` 和模板版 `reports/YYYY-MM/email.md` 并提交。不发任何通知。也可以在 Actions 页手动运行，可指定月份。
- 你的 Claude 每月定时任务按 `.claude/skills/media-report/SKILL.md` 的「每月写报告」流程：读 `facts.md`、`persona.md`、`config.yaml`，写月报，逐条核对数字，用 Gmail 发给你，存成 `reports/YYYY-MM/roast.md`。有 `facts.md` 但没有 `roast.md` 的月份会被补发。
- `persona.md` 是写作风格：平淡地总结，让数据自己说话，不用攻击性语言。想换风格就改它，或者跟 Claude 说。
- 数据太少的月份（听歌少于 30 次且观影少于 3 部）算「稀薄月」，月报写短一点。
- `pages.yml` 把每个月做成一页页竖屏幻灯片（`taste-wrapped slides`）：封面、听歌总览、Top 5 艺人和歌曲、单曲循环、一天里的时段、新艺人、观影总览、评分分布、最高分和最低分、年代分布、月报文字和小结。数字来自统计文件，文字来自 `roast.md`（还没写时只放数据页）。公开仓库部署到 GitHub Pages（Settings → Pages → Source 选 GitHub Actions）；私有仓库部署到 Cloudflare Pages，需要仓库 Secrets `CLOUDFLARE_API_TOKEN` 和 `CLOUDFLARE_ACCOUNT_ID`。加一个 Secret `SLIDES_PASSWORD` 就会把所有页面加密，输对密码才能看。把网址填进 `config.yaml` 的 `slides.url`，Claude 发信时会附上当月链接。
- 工作流从本仓库的标签安装核心包（`TASTE_WRAPPED_REF`），在模板仓库本身不运行。

## 接下来

1. **阶段 6**：配置向导（建仓库、连 Gmail、建定时任务、试运行）、`AGENTS.md`、配置检查。
2. **阶段 7**：发 PyPI、演示报告、完整 README 和教程。

## 本地开发

```sh
pip install -e '.[dev]'
taste-wrapped check                       # 检查 config.yaml
taste-wrapped collect                     # 抓听歌记录和观影日记
taste-wrapped report --month 2026-11      # 写统计、事实清单和模板版报告
taste-wrapped slides --out _site          # 生成幻灯片（设了 SLIDES_PASSWORD 就加密）
pytest
```

影片信息来自 [TMDB](https://www.themoviedb.org/)。This product uses the TMDB API but is not endorsed or certified by TMDB.
