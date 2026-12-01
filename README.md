# taste-wrapped

A monthly roast of what you listened to and watched.

每月 1 号，让 AI 毒舌点评你上个月听的歌和看的片。

> 开发中。目前处于阶段 2：每天抓 ListenBrainz 听歌记录和 Letterboxd 观影日记，每月 1 号出模板版文字报告，用 Issue 通知。

## 工作方式

- `collect.yml` 每天跑一次 `taste-wrapped collect`：把本月和上月的新听歌记录追加到 `data/listens/YYYY-MM.jsonl`；读 Letterboxd 主页 RSS，把新日记条目按观看日期追加到 `data/films/YYYY-MM.jsonl`；配了 `TMDB_API_KEY` 就补类型、导演、片长、国家，缓存在 `data/tmdb/movies.json`。有新数据才提交。
- 数据太少的月份（听歌少于 30 次且观影少于 3 部）算「稀薄月」，报告换成专门的吐槽。
- `report.yml` 在月初每小时醒一次，由 `taste-wrapped due` 按 `config.yaml` 的时区判断是不是到了 1 号 `report.hour` 点；到了就补抓一次、写 `data/stats/YYYY-MM.json` 和 `reports/YYYY-MM/email.md`，再开一个 @仓库主人 的 Issue。也可以在 Actions 页手动运行，可指定月份。
- 送达：Issue 会 @仓库主人，GitHub 按你的通知设置发邮件，但机器人开的 Issue 不一定能稳定发出邮件。建议同时配 [Resend](https://resend.com) 直接发 HTML 邮件：

  ```sh
  gh secret set RESEND_API_KEY   # resend.com 免费账号的 API key
  gh secret set EMAIL_TO         # 收件邮箱；没有自己的域名时，只能发到注册 Resend 的那个邮箱
  gh secret set EMAIL_FROM       # 可选，有已验证的域名时填，如 "月报 <report@你的域名>"
  ```

  收件邮箱放在 Secret 里，不写进 `config.yaml`，公开仓库也不会暴露。
- 两个工作流从本仓库的标签安装核心包（`TASTE_WRAPPED_REF`），在模板仓库本身不运行。

## 本地开发

```sh
pip install -e '.[dev]'
taste-wrapped check                       # 检查 config.yaml
taste-wrapped collect                     # 抓听歌记录和观影日记
taste-wrapped report --month 2026-11      # 写统计和文字报告
pytest
```

影片信息来自 [TMDB](https://www.themoviedb.org/)。This product uses the TMDB API but is not endorsed or certified by TMDB.
