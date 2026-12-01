# taste-wrapped

A monthly roast of what you listened to and watched.

每月 1 号，让 AI 毒舌点评你上个月听的歌和看的片。

> 开发中。目前处于阶段 1：每天抓 ListenBrainz 听歌记录，每月 1 号出模板版文字报告，用 Issue 通知。

## 工作方式

- `collect.yml` 每天跑一次 `taste-wrapped collect`，把本月和上月的新记录追加到 `data/listens/YYYY-MM.jsonl`，有新数据才提交。
- `report.yml` 在月初每小时醒一次，由 `taste-wrapped due` 按 `config.yaml` 的时区判断是不是到了 1 号 `report.hour` 点；到了就补抓一次、写 `data/stats/YYYY-MM.json` 和 `reports/YYYY-MM/email.md`，再开一个 @仓库主人 的 Issue。也可以在 Actions 页手动运行，可指定月份。
- 两个工作流从本仓库的标签安装核心包（`TASTE_WRAPPED_REF`），在模板仓库本身不运行。

## 本地开发

```sh
pip install -e '.[dev]'
taste-wrapped check                       # 检查 config.yaml
taste-wrapped collect                     # 抓本月和上月的听歌记录
taste-wrapped report --month 2026-11      # 写统计和文字报告
pytest
```
