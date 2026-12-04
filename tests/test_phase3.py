"""Phase 3: fact sheet, persona, and the hand-off to the user's own Claude."""

import filecmp
import json
import re
from pathlib import Path

import pytest

from taste_wrapped import cli
from taste_wrapped.facts import render_facts
from taste_wrapped.report import render_email

ROOT = Path(__file__).resolve().parents[1]

MUSIC = {
    "total_listens": 412, "distinct_artists": 57, "distinct_tracks": 190,
    "top_artists": [{"name": "Radiohead", "plays": 120}, {"name": "Björk", "plays": 40}],
    "top_tracks": [{"track": "Reckoner", "artist": "Radiohead", "plays": 31}],
    "top_artist_share": 0.291,
    "loop_king": {"track": "Reckoner", "artist": "Radiohead", "date": "2026-11-14", "plays": 11},
    "busiest_day": {"date": "2026-11-14", "plays": 48},
    "active_days": 27,
    "hours": [10] * 6 + [5] * 6 + [8] * 6 + [9] * 5 + [40],
    "peak_hour": 23,
    "time_of_day": {"late_night": 60, "morning": 30, "afternoon": 48, "evening": 85},
    "weekdays": [50, 60, 70, 80, 90, 30, 32],
    "new_artists": {"count": 9, "top": [{"name": "Arca", "plays": 7}]},
    "estimated_minutes": 1450,
    "duration_known_share": 0.8,
}
FILMS = {
    "total_films": 6, "distinct_films": 6, "rewatches": 2, "liked": 3, "reviewed": 1, "rated": 5,
    "average_rating": 3.3, "rating_distribution": {"1.5": 1, "3": 2, "4.5": 2}, "rating_persona": "moderate",
    "highest": [{"title": "Alpha", "year": 2020, "rating": 4.5, "date": "2026-11-03"}],
    "lowest": [{"title": "Beta", "year": 1994, "rating": 1.5, "date": "2026-11-20"}],
    "decades": {"1990s": 1, "2020s": 5}, "busiest_day": {"date": "2026-11-20", "films": 2},
    "tmdb": {"films_with_details": 5, "top_genres": [{"name": "剧情", "films": 4}],
             "top_directors": [{"name": "D", "films": 2}], "top_countries": [{"code": "US", "films": 3}],
             "runtime_minutes": 610},
}


def stats(**kw):
    base = {"month": "2026-11", "timezone": "Asia/Shanghai", "music": MUSIC, "films": FILMS, "thin": False}
    base.update(kw)
    return base


def test_facts_zh_has_every_number_spelled_out():
    text = render_facts(stats(), "zh")
    assert text.startswith("# 2026 年 11 月事实清单")
    for expected in ("播放总数：412 次", "1. Radiohead：120 次", "第一名艺人占全部播放的 29%",
                     "《Reckoner》— Radiohead，2026-11-14 一天放了 11 遍", "约 24 小时",
                     "深夜（0–6 点）：60 次，占 15%", "23:00–24:00，40 次", "周五，90 次",
                     "新发现艺人（之前月份从没听过）：9 位", "Arca：7 次",
                     "平均评分：3.3 星", "评分人格：中庸型", "《Beta》 (1994)，1.5 星 ★½",
                     "1990s 1 部", "2026-11-20，2 部", "总片长：约 10 小时", "剧情 4 部", "US 3 部",
                     "影片信息来自 TMDB"):
        assert expected in text, expected
    assert "稀薄月" not in text


def test_facts_full_lists_for_reading_taste():
    music = dict(MUSIC, artist_list=[{"name": "Radiohead", "plays": 120}, {"name": "安溥", "plays": 2}],
                 track_list=[{"track": "Reckoner", "artist": "Radiohead", "plays": 31}])
    films = dict(FILMS, entries=[{"title": "Yi Yi", "year": 2000, "rating": 5.0, "date": "2026-11-03", "liked": True, "rewatch": False},
                                 {"title": "Scavengers Reign", "year": 2023, "rating": None, "date": "2026-11-04", "liked": False, "rewatch": True}])
    text = render_facts(stats(music=music, films=films), "zh")
    assert "## 完整清单（用来读懂口味）" in text
    assert "Radiohead 120、安溥 2" in text and "- 《Reckoner》— Radiohead：31 次" in text
    assert "- 2026-11-03 《Yi Yi》 (2000)，5 星，喜欢" in text
    assert "- 2026-11-04 《Scavengers Reign》 (2023)，重看" in text
    assert text.index("完整清单") < text.index("数据说明")
    en = render_facts(stats(music=music, films=films), "en")
    assert "Full lists" in en and '- 2026-11-03 "Yi Yi" (2000), 5 stars, liked' in en
    # old stats files without the lists still render, just without the section
    assert "完整清单" not in render_facts(stats(), "zh")


def test_facts_en_thin_and_missing_sources():
    music = dict(MUSIC, total_listens=0, new_artists=None)
    text = render_facts(stats(music=None, films=dict(FILMS, tmdb=None, rating_persona=None), thin=True), "en")
    assert text.startswith("# Fact sheet for 2026-11")
    assert "thin month" in text and "ListenBrainz is not set up" in text
    assert "do not quote counts of genres" in text and "no rating persona" in text
    empty = render_facts(stats(music=music, films=None), "en")
    assert "No listens this month" in empty and "Letterboxd is not set up" in empty


def test_facts_cover_template_report_numbers():
    """Every number in the template report can also be found in the fact sheet."""
    facts = render_facts(stats(), "zh")
    email = render_email(stats(), "zh", "default")
    email = re.sub(r"<sub>.*?</sub>", "", email, flags=re.S)
    numbers = set(re.findall(r"\d+(?:\.\d+)?", email)) - {"2026", "11", "5", "0", "6", "12", "18", "24"}
    missing = sorted(n for n in numbers if n not in facts)
    assert not missing, missing


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "listenbrainz:\n  username: alice\ntimezone: Asia/Shanghai\nlanguage: zh\n", encoding="utf-8")
    return tmp_path


def test_cli_report_writes_facts_and_due_checks_them(repo, capsys):
    now = ["--root", str(repo), "--now", "2026-12-01T02:00:00+00:00"]
    assert cli.main(now + ["due"]) == 0
    assert capsys.readouterr().out.strip() == "2026-11"
    assert cli.main(now + ["report"]) == 0
    folder = repo / "reports/2026-11"
    assert (folder / "facts.md").read_text(encoding="utf-8").startswith("# 2026 年 11 月事实清单")
    assert (folder / "email.md").is_file()
    assert json.loads((repo / "data/stats/2026-11.json").read_text(encoding="utf-8"))["month"] == "2026-11"
    capsys.readouterr()
    assert cli.main(now + ["due"]) == 0
    assert capsys.readouterr().out.strip() == ""


def test_report_workflow_only_hands_off_data():
    wf = (ROOT / ".github/workflows/report.yml").read_text(encoding="utf-8")
    assert "gh issue" not in wf and "issues: write" not in wf
    assert "resend" not in wf.lower()


def test_workflows_install_current_version():
    from taste_wrapped import __version__
    for name in ("collect.yml", "report.yml", "slides.yml"):
        assert f"TASTE_WRAPPED_REF: v{__version__}" in (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")


def test_skill_copies_match_and_persona_exists():
    a, b = ROOT / ".claude/skills/media-report", ROOT / ".agents/skills/media-report"
    cmp = filecmp.dircmp(a, b)
    assert not cmp.left_only and not cmp.right_only and not cmp.diff_files
    skill = (a / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\nname: media-report\n")
    assert "facts.md" in skill and "send_message" in skill and "resend" not in skill.lower()
    persona = (ROOT / "persona.md").read_text(encoding="utf-8")
    assert "绝不碰" in persona and "不用的语言" in persona


@pytest.mark.parametrize("tone", ["mild", "default", "sharp"])
def test_template_report_is_plain_not_self_styled_roast(tone):
    text = render_email(stats(), "zh", tone)
    assert "以下是你 11 月的听歌和观影总结。" in text
    assert "毒舌" not in text and "吐槽" not in text
