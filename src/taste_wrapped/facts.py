"""Fact sheet: turns the stats JSON into reports/YYYY-MM/facts.md.

This is the only source of numbers the user's Claude may quote when it
writes the monthly roast. Every figure is spelled out ready to use
(percentages, hours, star counts), so the writer never has to do arithmetic
and every number in the roast can be found here word for word.
"""

from __future__ import annotations

from typing import Any

from taste_wrapped.report import PERSONAS, TIME_NAMES, stars


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _hours(minutes: float) -> str:
    return f"{minutes / 60:.0f}"


class _Sheet:
    def __init__(self, zh: bool):
        self.zh = zh
        self.lines: list[str] = []

    def t(self, zh: str, en: str) -> str:
        return zh if self.zh else en

    def head(self, zh: str, en: str) -> None:
        if self.lines and self.lines[-1] != "":
            self.lines.append("")
        self.lines += [f"## {self.t(zh, en)}", ""]

    def fact(self, zh: str, en: str) -> None:
        self.lines.append(f"- {self.t(zh, en)}")


def _music(sh: _Sheet, s: dict[str, Any]) -> None:
    sh.head("听歌（ListenBrainz）", "Listening (ListenBrainz)")
    total = s["total_listens"]
    if not total:
        sh.fact("本月没有任何听歌记录（可能没听，也可能 Spotify 没同步到 ListenBrainz）",
                "No listens this month (either none, or Spotify did not sync to ListenBrainz)")
        return
    sh.fact(f"播放总数：{total} 次", f"Total plays: {total}")
    sh.fact(f"不同艺人：{s['distinct_artists']} 位", f"Distinct artists: {s['distinct_artists']}")
    sh.fact(f"不同歌曲：{s['distinct_tracks']} 首", f"Distinct tracks: {s['distinct_tracks']}")
    sh.fact(f"估算听歌时长：约 {_hours(s['estimated_minutes'])} 小时（估算值，写的时候要说「约」）",
            f"Estimated listening time: about {_hours(s['estimated_minutes'])} hours (an estimate; say \"about\")")
    sh.fact(f"有听歌的天数：{s['active_days']} 天", f"Days with any listening: {s['active_days']}")

    sh.lines.append("")
    sh.lines.append(sh.t("Top 艺人：", "Top artists:"))
    for i, a in enumerate(s["top_artists"], 1):
        sh.lines.append(f"{i}. {a['name']}：{a['plays']} 次" if sh.zh else f"{i}. {a['name']}: {a['plays']} plays")
    sh.lines.append("")
    sh.fact(f"第一名艺人占全部播放的 {_pct(s['top_artist_share'])}",
            f"The top artist got {_pct(s['top_artist_share'])} of all plays")

    sh.lines.append("")
    sh.lines.append(sh.t("Top 歌曲：", "Top tracks:"))
    for i, t in enumerate(s["top_tracks"], 1):
        sh.lines.append(f"{i}. 《{t['track']}》— {t['artist']}：{t['plays']} 次" if sh.zh
                        else f"{i}. \"{t['track']}\" by {t['artist']}: {t['plays']} plays")
    sh.lines.append("")

    king = s["loop_king"]
    if king:
        sh.fact(f"单曲循环之王：《{king['track']}》— {king['artist']}，{king['date']} 一天放了 {king['plays']} 遍",
                f"Loop king: \"{king['track']}\" by {king['artist']}, {king['plays']} plays on {king['date']}")
    else:
        sh.fact("没有哪首歌在同一天放到 3 遍以上，本月没有单曲循环之王",
                "No track was played 3+ times in one day, so no loop king this month")
    if s["busiest_day"]:
        d = s["busiest_day"]
        sh.fact(f"听得最多的一天：{d['date']}，{d['plays']} 首", f"Busiest day: {d['date']}, {d['plays']} plays")

    tod = s["time_of_day"]
    for key in ("late_night", "morning", "afternoon", "evening"):
        sh.fact(f"{TIME_NAMES['zh'][key]}：{tod[key]} 次，占 {_pct(tod[key] / total)}",
                f"{TIME_NAMES['en'][key]}: {tod[key]} plays, {_pct(tod[key] / total)}")
    if s["peak_hour"] is not None:
        h = s["peak_hour"]
        sh.fact(f"播放最多的整点时段：{h}:00–{h + 1}:00，{s['hours'][h]} 次",
                f"Peak hour: {h}:00–{h + 1}:00, {s['hours'][h]} plays")
    names_zh = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    names_en = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    wd = s["weekdays"]
    top_wd = max(range(7), key=lambda i: (wd[i], -i))
    sh.fact(f"播放最多的星期几：{names_zh[top_wd]}，{wd[top_wd]} 次", f"Busiest weekday: {names_en[top_wd]}, {wd[top_wd]} plays")

    new = s["new_artists"]
    if new is None:
        sh.fact("新发现艺人：没有更早月份的数据，无法判断（不要写这一项）",
                "New artists: no earlier months on file, so unknown (do not mention)")
    else:
        sh.fact(f"新发现艺人（之前月份从没听过）：{new['count']} 位",
                f"New artists (never played in earlier months): {new['count']}")
        for a in new["top"]:
            sh.lines.append(f"  - {a['name']}：{a['plays']} 次" if sh.zh else f"  - {a['name']}: {a['plays']} plays")


def _film_line(f: dict[str, Any], zh: bool) -> str:
    year = f" ({f['year']})" if f.get("year") else ""
    name = f"《{f['title']}》{year}" if zh else f"\"{f['title']}\"{year}"
    rating = f"，{f['rating']:g} 星 {stars(f['rating'])}" if zh else f", {f['rating']:g} stars {stars(f['rating'])}"
    return name + rating + (f"，{f['date']} 看的" if zh else f", watched {f['date']}")


def _films(sh: _Sheet, s: dict[str, Any]) -> None:
    sh.head("观影（Letterboxd 日记）", "Films (Letterboxd diary)")
    total = s["total_films"]
    if not total:
        sh.fact("本月日记里没有任何影片（只点「看过」不写日记的片统计不到）",
                "No films in the diary this month (films only marked watched, without a diary entry, are not counted)")
        return
    sh.fact(f"看片总数：{total} 部（日记条目）", f"Films logged: {total} (diary entries)")
    if s["distinct_films"] != total:
        sh.fact(f"去掉同月重复后：{s['distinct_films']} 部", f"Distinct films: {s['distinct_films']}")
    sh.fact(f"重看：{s['rewatches']} 部", f"Rewatches: {s['rewatches']}")
    sh.fact(f"点了喜欢：{s['liked']} 部", f"Liked: {s['liked']}")
    sh.fact(f"写了短评：{s['reviewed']} 部", f"Reviewed: {s['reviewed']}")
    sh.fact(f"打了分：{s['rated']} 部", f"Rated: {s['rated']}")
    if s["average_rating"] is not None:
        sh.fact(f"平均评分：{s['average_rating']:g} 星（满分 5 星）", f"Average rating: {s['average_rating']:g} stars (out of 5)")
    if s["rating_distribution"]:
        dist = ("、" if sh.zh else ", ").join(
            (f"{k} 星 {n} 部" if sh.zh else f"{k} stars: {n}") for k, n in s["rating_distribution"].items())
        sh.fact(f"评分分布：{dist}", f"Rating spread: {dist}")
    if s["rating_persona"]:
        sh.fact(f"评分人格：{PERSONAS['zh'][s['rating_persona']]}", f"Rating persona: {PERSONAS['en'][s['rating_persona']]}")
    else:
        sh.fact("打分的片少于 3 部，不判断评分人格", "Fewer than 3 rated films, so no rating persona")
    if s["highest"]:
        sh.lines.append("")
        sh.lines.append(sh.t("最高分：", "Highest rated:"))
        sh.lines += [f"- {_film_line(f, sh.zh)}" for f in s["highest"]]
    if s["lowest"]:
        sh.lines.append("")
        sh.lines.append(sh.t("最低分：", "Lowest rated:"))
        sh.lines += [f"- {_film_line(f, sh.zh)}" for f in s["lowest"]]
    sh.lines.append("")
    if s["decades"]:
        dec = ("、" if sh.zh else ", ").join(f"{k} {n} 部" if sh.zh else f"{k}: {n}" for k, n in s["decades"].items())
        sh.fact(f"上映年代：{dec}", f"Release decades: {dec}")
    if s["busiest_day"] and s["busiest_day"]["films"] >= 2:
        d = s["busiest_day"]
        sh.fact(f"一天看得最多：{d['date']}，{d['films']} 部", f"Most in one day: {d['date']}, {d['films']} films")

    tm = s["tmdb"]
    if not tm:
        sh.fact("没有 TMDB 详情：不要写类型、导演、片长、国家的统计数字；片子的风格、国家和文化背景可以按你对作品的了解来谈",
                "No TMDB details: do not quote counts of genres, directors, runtime or countries; you may discuss style, country and culture from what you know of the films")
        return
    sh.fact(f"有 TMDB 详情的片：{tm['films_with_details']} 部（下面几项只按这些片算）",
            f"Films with TMDB details: {tm['films_with_details']} (the items below only count these)")
    if tm["runtime_minutes"]:
        sh.fact(f"总片长：约 {_hours(tm['runtime_minutes'])} 小时", f"Total runtime: about {_hours(tm['runtime_minutes'])} hours")
    if tm["top_genres"]:
        sh.fact("类型：" + "、".join(f"{x['name']} {x['films']} 部" for x in tm["top_genres"]),
                "Genres: " + ", ".join(f"{x['name']} {x['films']}" for x in tm["top_genres"]))
    if tm["top_directors"]:
        sh.fact("导演：" + "、".join(f"{x['name']} {x['films']} 部" for x in tm["top_directors"]),
                "Directors: " + ", ".join(f"{x['name']} {x['films']}" for x in tm["top_directors"]))
    if tm["top_countries"]:
        sh.fact("国家和地区（ISO 代码）：" + "、".join(f"{x['code']} {x['films']} 部" for x in tm["top_countries"]),
                "Countries (ISO codes): " + ", ".join(f"{x['code']} {x['films']}" for x in tm["top_countries"]))


def _lists(sh: _Sheet, music: dict[str, Any] | None, films: dict[str, Any] | None) -> None:
    """Full lists, so the writer can judge genres, languages and cultural background."""
    artists = (music or {}).get("artist_list") or []
    tracks = (music or {}).get("track_list") or []
    entries = (films or {}).get("entries") or []
    if not (artists or tracks or entries):
        return
    sh.head("完整清单（用来读懂口味）", "Full lists (for reading the taste)")
    sh.lines.append(sh.t(
        "下面是这个月听过的艺人、歌曲和看过的片。用它们判断曲风、语言、年代、国家和文化背景；"
        "这些判断来自你对作品本身的了解，不来自这份清单。名字和次数照抄，不要自己数「几首是某种曲风」。",
        "What was played and watched this month. Use it to judge genre, language, era, country and cultural "
        "background from what you know about the works. Copy names and counts as given; do not count how many fall in a genre yourself.",
    ))
    if artists:
        sh.lines += ["", sh.t(f"艺人（按播放次数，最多 {len(artists)} 位）：", f"Artists (by plays, up to {len(artists)}):")]
        sep = "、" if sh.zh else ", "
        sh.lines.append(sep.join(f"{a['name']} {a['plays']}" for a in artists))
    if tracks:
        sh.lines += ["", sh.t(f"歌曲（按播放次数，最多 {len(tracks)} 首）：", f"Tracks (by plays, up to {len(tracks)}):")]
        for x in tracks:
            sh.lines.append(f"- 《{x['track']}》— {x['artist']}：{x['plays']} 次" if sh.zh
                            else f"- \"{x['track']}\" by {x['artist']}: {x['plays']}")
    if entries:
        sh.lines += ["", sh.t("看过的片（按日期）：", "Films watched (by date):")]
        for f in entries:
            year = f" ({f['year']})" if f.get("year") else ""
            bits = []
            if f.get("rating") is not None:
                bits.append(f"{f['rating']:g} 星" if sh.zh else f"{f['rating']:g} stars")
            if f.get("liked"):
                bits.append(sh.t("喜欢", "liked"))
            if f.get("rewatch"):
                bits.append(sh.t("重看", "rewatch"))
            extra = ("，" if sh.zh else ", ") + ("，" if sh.zh else ", ").join(bits) if bits else ""
            name = f"《{f['title']}》{year}" if sh.zh else f"\"{f['title']}\"{year}"
            sh.lines.append(f"- {f['date']} {name}{extra}")


def render_facts(s: dict[str, Any], language: str) -> str:
    zh = language == "zh"
    sh = _Sheet(zh)
    month = s["month"]
    y, m = month.split("-")
    sh.lines += [f"# {y} 年 {int(m)} 月事实清单" if zh else f"# Fact sheet for {month}", ""]
    sh.lines.append(sh.t(
        "写月报时数字和名字只能用这里出现的，不要自己加减乘除。对作品本身的了解（曲风、语言、国家、文化背景）可以用你自己的知识，但只写有把握的。",
        "Only quote numbers and names that appear here, and do not compute new numbers. What you know about the works themselves (genre, language, country, cultural background) may come from your own knowledge, if you are sure of it.",
    ))
    sh.lines.append("")
    sh.fact(f"月份：{month}（按 {s['timezone']} 时区切分）", f"Month: {month} (cut in the {s['timezone']} time zone)")
    music, films = s.get("music"), s.get("films")
    if s.get("thin"):
        sh.fact("这是「稀薄月」：听歌少于 30 次，且观影少于 3 部。月报要短，吐槽素材太少这件事本身",
                "This is a thin month: under 30 plays and under 3 films. Keep the roast short and make the lack of material the joke")
    if music is None:
        sh.fact("没有配置 ListenBrainz，不写听歌部分", "ListenBrainz is not set up; skip listening")
    if films is None:
        sh.fact("没有配置 Letterboxd，不写观影部分", "Letterboxd is not set up; skip films")
    if music is not None:
        _music(sh, music)
    if films is not None:
        _films(sh, films)

    _lists(sh, music, films)

    sh.head("数据说明", "About the data")
    if music is not None:
        sh.fact("听歌时长是估算：缺时长的歌按 3.5 分钟算；Spotify 同步到 ListenBrainz 偶尔会漏记",
                "Listening time is estimated (3.5 min per track when unknown); Spotify sync to ListenBrainz can miss a few plays")
    if films is not None:
        sh.fact("观影只统计 Letterboxd 日记里的条目", "Films come from the Letterboxd diary only")
        if films.get("tmdb"):
            sh.fact("影片信息来自 TMDB", "Film details from TMDB")
    return "\n".join(sh.lines) + "\n"
