"""Phase 5: swipeable slide pages."""

import html
import json
import re
from pathlib import Path

import pytest

from taste_wrapped import cli
from taste_wrapped.slides import parse_roast, write_slides
from taste_wrapped.slides import render_month as _render_raw


def render_month(*args):
    # Pages are pure ASCII (non-ASCII as HTML entities); compare against the text a browser shows.
    return html.unescape(_render_raw(*args))

STATS = {
    "month": "2026-11",
    "timezone": "Asia/Shanghai",
    "music": {
        "total_listens": 412, "distinct_artists": 57, "distinct_tracks": 190,
        "top_artists": [{"name": "Radiohead", "plays": 120}, {"name": "Björk & <Co>", "plays": 40}],
        "top_tracks": [{"track": "Reckoner", "artist": "Radiohead", "plays": 31}],
        "top_artist_share": 0.291,
        "loop_king": {"track": "Reckoner", "artist": "Radiohead", "date": "2026-11-14", "plays": 17},
        "busiest_day": {"date": "2026-11-14", "plays": 60}, "active_days": 25,
        "hours": [5] * 24, "peak_hour": 23,
        "time_of_day": {"late_night": 30, "morning": 30, "afternoon": 30, "evening": 30},
        "weekdays": [1] * 7, "new_artists": {"count": 4, "top": [{"name": "Arca", "plays": 9}]},
        "estimated_minutes": 1500, "duration_known_share": 0.9,
    },
    "films": {
        "total_films": 3, "distinct_films": 3, "rewatches": 0, "liked": 1, "reviewed": 1, "rated": 2,
        "average_rating": 3.25, "rating_distribution": {"2": 1, "4.5": 1}, "rating_persona": "polarized",
        "highest": [{"title": "Yi Yi", "year": 2000, "rating": 4.5, "date": "2026-11-03"}],
        "lowest": [{"title": "Bad Film", "year": 2014, "rating": 2.0, "date": "2026-11-25"}],
        "decades": {"2000s": 1, "2010s": 2}, "busiest_day": {"date": "2026-11-03", "films": 1}, "tmdb": None,
    },
    "thin": False,
}

ROAST = """---
month: 2026-11
tone: default
---

# 2026 年 11 月影音报告

以下是你 11 月的听歌和观影总结。

> 本月关键词：23 点以后的 Radiohead

## 🎧 听歌

一共 **412** 次，
其中 Radiohead 占 29%。

- 第一条
- 第二条

## 🎬 观影

看了 3 部。

## 小结

平平无奇的一个月。
"""


def test_parse_roast_splits_sections():
    r = parse_roast(ROAST)
    assert r["keyword"] == "23 点以后的 Radiohead"
    assert r["music"][0] == {"title": None, "lines": ["一共 **412** 次，", "其中 Radiohead 占 29%。"]}
    assert r["music"][1] == {"title": None, "lines": ["- 第一条", "- 第二条"]}
    assert r["films"] == [{"title": None, "lines": ["看了 3 部。"]}]
    assert r["summary"] == [{"title": None, "lines": ["平平无奇的一个月。"]}]
    assert r["summary_title"] == "小结"


DEEP = """# 2026 年 11 月影音报告

> 本月关键词：圣诞歌和恐怖片

## 🎧 听歌

### 听歌习惯

第一段习惯。

第二段习惯。

### 曲风

曲风一段。

- 列表一

- 列表二

### 语言和文化

文化一段。

## 🎬 观影

### 风格

风格一段。

## 🪞 这个月的你

画像第一段。

画像第二段。
"""


def test_parse_roast_keeps_sub_headings_and_paragraphs():
    r = parse_roast(DEEP)
    assert [p["title"] for p in r["music"]] == ["听歌习惯", "听歌习惯", "曲风", "曲风", "语言和文化"]
    assert r["music"][3]["lines"] == ["- 列表一", "- 列表二"]
    assert r["films"] == [{"title": "风格", "lines": ["风格一段。"]}]
    assert r["summary_title"] == "🪞 这个月的你"
    assert len(r["summary"]) == 2


def test_every_paragraph_gets_its_own_slide():
    page = render_month(STATS, DEEP, "zh")
    without = render_month(STATS, None, "zh")
    # 5 music paragraphs + 1 film paragraph + 2 summary paragraphs replace the one plain ending
    assert page.count('<section class="slide') == without.count('<section class="slide') + 5 + 1 + 2 - 1
    assert "关于听歌 · 曲风" in page and "关于观影 · 风格" in page
    assert page.count(">这个月的你<") == 2 and "画像第二段。" in page
    # the data note sits on the last slide only
    assert page.count('class="note"') == 1
    assert page.index('class="note"') > page.index("画像第二段。")


def test_render_with_roast_uses_its_words_and_escapes_names():
    page = render_month(STATS, ROAST, "zh")
    assert "23 点以后的 Radiohead" in page
    assert "<strong>412</strong>" in page and "一共 <strong>412</strong> 次，其中" in page
    assert "<li>第一条</li>" in page
    assert "平平无奇的一个月。" in page
    raw = _render_raw(STATS, ROAST, "zh")
    assert "Bj&#246;rk &amp; &lt;Co&gt;" in raw and "<Co>" not in raw
    assert 'name="robots" content="noindex' in page
    assert page.count('class="slide') >= 10


def test_render_without_roast_still_has_data_and_plain_ending():
    page = render_month(STATS, None, "zh")
    assert "关于听歌" not in page
    assert "11 月：412 次播放，3 部电影。下个月见。" in page
    assert "毒舌" not in page


def test_render_english_and_music_only():
    stats = dict(STATS, films=None)
    page = render_month(stats, None, "en")
    assert "November 2026" in page and "Watching" not in page


def test_write_slides_uses_roast_when_present(tmp_path):
    assert write_slides(tmp_path, "2026-11") is None
    (tmp_path / "data" / "stats").mkdir(parents=True)
    (tmp_path / "data" / "stats" / "2026-11.json").write_text(json.dumps(STATS), encoding="utf-8")
    out = write_slides(tmp_path, "2026-11")
    assert out == tmp_path / "reports" / "2026-11" / "slides.html"
    assert "关于听歌" not in out.read_text(encoding="utf-8")
    (out.parent / "roast.md").write_text(ROAST, encoding="utf-8")
    write_slides(tmp_path, "2026-11")
    page = html.unescape(out.read_text(encoding="utf-8"))
    assert "关于听歌" in page and "23 点以后的 Radiohead" in page


def test_page_is_self_contained_and_readable_without_js():
    page = render_month(STATS, ROAST, "zh")
    assert "http://" not in page and "https://" not in page and " src=" not in page
    # hidden-until-shown states only apply once the inline script adds .js
    assert ".js .slide:not(.on)>*{opacity:0" in page and "className+=' js'" in page


def test_cli_slides_and_report(tmp_path):
    (tmp_path / "config.yaml").write_text("letterboxd:\n  username: x\ntimezone: UTC\n", encoding="utf-8")
    (tmp_path / "data" / "stats").mkdir(parents=True)
    (tmp_path / "data" / "stats" / "2026-11.json").write_text(json.dumps(STATS), encoding="utf-8")
    assert cli.main(["--root", str(tmp_path), "slides", "--month", "2026-11"]) == 0
    assert "Radiohead" in (tmp_path / "reports" / "2026-11" / "slides.html").read_text(encoding="utf-8")
    assert cli.main(["--root", str(tmp_path), "slides", "--month", "2026-10"]) == 1
    assert cli.main(["--root", str(tmp_path), "slides", "--all"]) == 0
    assert cli.main(["--root", str(tmp_path), "report", "--month", "2026-10"]) == 0
    assert (tmp_path / "reports" / "2026-10" / "slides.html").is_file()



def test_template_files_mention_slides():
    root = Path(__file__).resolve().parents[1]
    assert (root / ".github" / "workflows" / "slides.yml").is_file()
    assert not (root / ".github" / "workflows" / "pages.yml").exists()
    skill = (root / ".claude" / "skills" / "media-report" / "SKILL.md").read_text(encoding="utf-8")
    assert "slides.html" in skill and "cloudflare" not in skill.lower()


def test_page_still_reads_without_its_stylesheet():
    # Email apps' attachment previews drop <style> and <script>: colours and bar sizes are inline too.
    page = render_month(STATS, ROAST, "zh")
    assert page.count('<section class="slide') == page.count("background-color:#")  or "background-color:#1b1530" in page
    assert 'style="display:inline-block;vertical-align:middle;height:12px;border-radius:6px;background-color:' in page
    assert "var(" not in "".join(re.findall(r'style="([^"]*)"', page)).replace("--", "")


def test_page_is_pure_ascii():
    # Email attachments are sometimes re-encoded on the way; entities survive any of them.
    page = _render_raw(STATS, ROAST, "zh")
    page.encode("ascii")
    assert "&#20851;&#20110;&#21548;&#27468;" in page  # 关于听歌
