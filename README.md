# taste-wrapped

A sharp monthly summary of what you listened to and watched.

每月 1 号，你自己的 Claude 给你上个月听的歌和看的片写一份总结。

语气平淡克制，开头就是「以下是你上个月的总结」；不自称毒舌，不用攻击性语言，只做总结和解构。犀利来自总结得准，而不是说得狠。

> 开发中。阶段 0 到 2 已完成：每天抓 ListenBrainz 听歌记录和 Letterboxd 观影日记，每月 1 号算好统计、写出模板版文字报告。完整方案见项目总方案文档。

## 怎么分工

**GitHub 只管数据，你的 Claude 负责写和发。** 两边不直接通信，你的仓库是中转站：

| 环节 | 谁来做 | 什么时候 | 做什么 |
| --- | --- | --- | --- |
| 每日抓取 `collect.yml` | GitHub Actions | 每天一次 | 抓新记录，去重后追加进当月文件；有新数据才提交 |
| 月度统计 `report.yml` | GitHub Actions | 每月 1 号早上（按你的时区） | 补抓一次，算好上月统计，写模板版报告，提交到仓库 |
| 每月写报告 | 你自己的 Claude（定时任务） | 每月 1 号，统计之后 | 读统计和人设，写月报，用你连好的 Gmail 发给你，把月报存回仓库 |
| 重写、调语气、问数据 | 你自己的 Claude（随时对话） | 你想改的时候 | 比如「把 11 月重写一遍，语气再冷一点」 |

这样分的好处：

- 数字都由代码算，Claude 只能引用算好的数字，不会编。
- GitHub 里不放 Claude 令牌，不需要 API key，也不需要任何第三方发信服务或邮箱密码。仓库 Secrets 里最多只有一个可选的 `TMDB_API_KEY`。
- 你的 Claude 哪天没跑成，数据照常收集，仓库里也有模板版报告，下次运行会补发。

需要：Claude Pro 或以上（能用定时任务、能连 Gmail；私有仓库还要连 GitHub）、GitHub 账号、ListenBrainz 已连 Spotify、Letterboxd 主页公开。

## 现在已经能做的

- `collect.yml` 每天跑一次 `taste-wrapped collect`：把本月和上月的新听歌记录追加到 `data/listens/YYYY-MM.jsonl`；读 Letterboxd 主页 RSS，把新日记条目按观看日期追加到 `data/films/YYYY-MM.jsonl`；配了 `TMDB_API_KEY` 就补类型、导演、片长、国家，缓存在 `data/tmdb/movies.json`。有新数据才提交。
- `report.yml` 在月初每小时醒一次，由 `taste-wrapped due` 按 `config.yaml` 的时区判断是不是到了 1 号 `report.hour` 点；到了就补抓一次，写 `data/stats/YYYY-MM.json` 和模板版 `reports/YYYY-MM/email.md`。也可以在 Actions 页手动运行，可指定月份。
- 数据太少的月份（听歌少于 30 次且观影少于 3 部）算「稀薄月」，报告换成专门的写法。
- 两个工作流从本仓库的标签安装核心包（`TASTE_WRAPPED_REF`），在模板仓库本身不运行。

## 接下来

1. **阶段 3**：`report.yml` 只做数据交接，多写一份 `reports/YYYY-MM/facts.md`（Claude 唯一能引用的数字来源），不再开 Issue 通知（实测 @ 通知不一定变成邮件）；加默认 `persona.md`。
2. **阶段 4**：把「每月写报告」的步骤写进 SKILL.md，由你的 Claude 定时任务执行：确认统计已就位 → 读 `facts.md`、`persona.md`、`config.yaml` → 写月报 → 对照数字 → 用 Gmail 发出 → 存成 `reports/YYYY-MM/roast.md`。没有 `roast.md` 的月份会被补发。
3. **阶段 5**：竖屏幻灯片，部署到 Pages，链接附在月报邮件里。
4. **阶段 6**：配置向导（建仓库、连 Gmail、建定时任务、试运行）、`AGENTS.md`、配置检查。
5. **阶段 7**：发 PyPI、演示报告、完整 README 和教程。

## 本地开发

```sh
pip install -e '.[dev]'
taste-wrapped check                       # 检查 config.yaml
taste-wrapped collect                     # 抓听歌记录和观影日记
taste-wrapped report --month 2026-11      # 写统计和模板版文字报告
pytest
```

影片信息来自 [TMDB](https://www.themoviedb.org/)。This product uses the TMDB API but is not endorsed or certified by TMDB.
