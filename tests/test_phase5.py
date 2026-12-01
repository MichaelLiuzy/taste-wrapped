"""Phase 5: swipeable slide pages."""

import json
from pathlib import Path

import pytest

from taste_wrapped import cli
from taste_wrapped.config import ConfigError, parse_config
from taste_wrapped.slides import build_site, decrypt_page, parse_roast, render_month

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
    assert r["music"][0] == ["一共 **412** 次，", "其中 Radiohead 占 29%。"]
    assert r["music"][1] == ["- 第一条", "- 第二条"]
    assert r["films"] == [["看了 3 部。"]]
    assert r["summary"] == [["平平无奇的一个月。"]]


def test_render_with_roast_uses_its_words_and_escapes_names():
    page = render_month(STATS, ROAST, "zh")
    assert "23 点以后的 Radiohead" in page
    assert "<strong>412</strong>" in page and "一共 <strong>412</strong> 次，其中" in page
    assert "<li>第一条</li>" in page
    assert "平平无奇的一个月。" in page
    assert "Björk &amp; &lt;Co&gt;" in page and "<Co>" not in page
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


def test_site_with_password_is_encrypted(tmp_path):
    (tmp_path / "data" / "stats").mkdir(parents=True)
    (tmp_path / "data" / "stats" / "2026-11.json").write_text(json.dumps(STATS), encoding="utf-8")
    (tmp_path / "reports" / "2026-11").mkdir(parents=True)
    (tmp_path / "reports" / "2026-11" / "roast.md").write_text(ROAST, encoding="utf-8")
    out = tmp_path / "_site"
    assert build_site(tmp_path, out, "zh", "s3cret") == ["2026-11"]
    locked = (out / "2026-11" / "index.html").read_text(encoding="utf-8")
    assert "Radiohead" not in locked and "412" not in locked
    assert "23 点以后的 Radiohead" in decrypt_page(locked, "s3cret")
    with pytest.raises(Exception):
        decrypt_page(locked, "wrong")
    assert "2026-11/" in decrypt_page((out / "index.html").read_text(encoding="utf-8"), "s3cret")


def test_cli_slides(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text("letterboxd:\n  username: x\ntimezone: UTC\n", encoding="utf-8")
    (tmp_path / "data" / "stats").mkdir(parents=True)
    (tmp_path / "data" / "stats" / "2026-11.json").write_text(json.dumps(STATS), encoding="utf-8")
    monkeypatch.delenv("SLIDES_PASSWORD", raising=False)
    assert cli.main(["--root", str(tmp_path), "slides", "--out", str(tmp_path / "s")]) == 0
    assert "Radiohead" in (tmp_path / "s" / "2026-11" / "index.html").read_text(encoding="utf-8")


def test_slides_url_config():
    base = {"letterboxd": {"username": "x"}, "timezone": "UTC"}
    assert parse_config(base).slides_url is None
    assert parse_config(dict(base, slides={"url": "https://me.pages.dev"})).slides_url == "https://me.pages.dev/"
    with pytest.raises(ConfigError):
        parse_config(dict(base, slides={"url": "me.pages.dev"}))


def test_template_files_mention_slides():
    root = Path(__file__).resolve().parents[1]
    assert (root / ".github" / "workflows" / "pages.yml").is_file()
    assert "slides:" in (root / "config.yaml").read_text(encoding="utf-8")
