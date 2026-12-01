"""Template report: turns the stats JSON into reports/YYYY-MM/email.md.

No AI yet (that is phase 3). Every number printed here is read from the
stats dict, so the report can never disagree with data/stats/YYYY-MM.json.
"""

from __future__ import annotations

from typing import Any

TIME_NAMES = {
    "zh": {"late_night": "深夜（0–6 点）", "morning": "上午（6–12 点）", "afternoon": "下午（12–18 点）", "evening": "晚上（18–24 点）"},
    "en": {"late_night": "late night (0–6)", "morning": "morning (6–12)", "afternoon": "afternoon (12–18)", "evening": "evening (18–24)"},
}

PERSONAS = {
    "zh": {"generous": "慷慨型", "harsh": "严苛型", "polarized": "两极型", "moderate": "中庸型"},
    "en": {"generous": "the generous one", "harsh": "the harsh critic", "polarized": "all or nothing", "moderate": "the fence-sitter"},
}

CLOSERS = {
    "zh": {
        "mild": "总之，耳朵和眼睛都辛苦了，下个月继续。",
        "default": "以上数据仅供参考，你的品味不构成任何投资建议。",
        "sharp": "以上是本月总结。数据不会说谎，只是有时候说得比较直接。",
    },
    "en": {
        "mild": "Your ears and eyes worked hard this month. See you next month.",
        "default": "Past consumption is no guarantee of future taste.",
        "sharp": "That's the month. The data doesn't lie; it just doesn't soften things either.",
    },
}


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def stars(rating: float | None) -> str:
    if rating is None:
        return ""
    return "★" * int(rating) + ("½" if rating % 1 else "")


def _film_name(f: dict[str, Any], zh: bool) -> str:
    if zh:
        return f"《{f['title']}》" + (f"({f['year']})" if f.get("year") else "")
    return f"*{f['title']}*" + (f" ({f['year']})" if f.get("year") else "")


# --- music --------------------------------------------------------------

def _music_roasts(s: dict[str, Any], zh: bool) -> list[str]:
    total = s["total_listens"]
    out: list[str] = []
    if not total:
        return out
    top = s["top_artists"][0]
    share = s["top_artist_share"]
    if share >= 0.25:
        out.append(f"{_pct(share)} 的播放都给了 {top['name']}，建议直接办张年卡。" if zh
                   else f"{_pct(share)} of your plays went to {top['name']}. Just get a season pass.")
    elif s["distinct_artists"] >= 50:
        out.append(f"听了 {s['distinct_artists']} 位艺人，雨露均沾，每位都只分到一点点。" if zh
                   else f"{s['distinct_artists']} different artists. Everyone got a little; nobody got much.")
    night = s["time_of_day"]["late_night"]
    if night / total >= 0.2:
        out.append(f"{_pct(night / total)} 的歌是在凌晨 0 到 6 点放的，你的睡眠还好吗？" if zh
                   else f"{_pct(night / total)} of your plays were between midnight and 6 am. How's the sleep going?")
    king = s["loop_king"]
    if king:
        out.append(f"{king['date']} 那天你把《{king['track']}》放了 {king['plays']} 遍，那天发生了什么？" if zh
                   else f"On {king['date']} you played \"{king['track']}\" {king['plays']} times. What happened that day?")
    new = s["new_artists"]
    if new is not None:
        if new["count"] == 0:
            out.append("这个月一个新艺人都没认识，舒适区住得挺舒服。" if zh
                       else "Not a single new artist this month. Comfort zone, population: you.")
        elif new["count"] >= 20:
            out.append(f"认识了 {new['count']} 位新艺人，耳朵在搞海选。" if zh
                       else f"{new['count']} new artists. Your ears are running auditions.")
    return out


def _music_section(s: dict[str, Any], lang: str) -> list[str]:
    zh = lang == "zh"
    total = s["total_listens"]
    lines = ["## 🎧 听歌" if zh else "## 🎧 Listening", ""]
    if total == 0:
        lines += ["这个月一首歌都没听，或者 ListenBrainz 没收到任何记录。检查一下 Spotify 有没有断开连接？" if zh
                  else "Zero listens this month, or ListenBrainz never got them. Is Spotify still connected?", ""]
        return lines
    hours = s["estimated_minutes"] / 60
    lines.append(f"这个月你听了 **{total}** 首歌，来自 **{s['distinct_artists']}** 位艺人，"
                 f"约 **{hours:.0f}** 小时（估算），有 {s['active_days']} 天在听。" if zh else
                 f"You played **{total}** tracks by **{s['distinct_artists']}** artists, "
                 f"about **{hours:.0f}** hours (estimated), on {s['active_days']} days.")
    lines += ["", "**Top 5 艺人**" if zh else "**Top 5 artists**", ""]
    for i, a in enumerate(s["top_artists"], 1):
        lines.append(f"{i}. {a['name']} · {a['plays']} 次" if zh else f"{i}. {a['name']} · {a['plays']} plays")
    lines += ["", "**Top 5 歌曲**" if zh else "**Top 5 tracks**", ""]
    for i, t in enumerate(s["top_tracks"], 1):
        lines.append(f"{i}. {t['track']} — {t['artist']} · {t['plays']} 次" if zh
                     else f"{i}. {t['track']} — {t['artist']} · {t['plays']} plays")
    lines.append("")
    king = s["loop_king"]
    if king:
        lines.append(f"- 单曲循环之王：《{king['track']}》，{king['date']} 一天放了 {king['plays']} 遍" if zh
                     else f"- Loop king: \"{king['track']}\", {king['plays']} plays on {king['date']}")
    if s["busiest_day"]:
        d = s["busiest_day"]
        lines.append(f"- 听得最多的一天：{d['date']}，{d['plays']} 首" if zh else f"- Busiest day: {d['date']}, {d['plays']} plays")
    tod = s["time_of_day"]
    peak = max(tod, key=lambda k: tod[k])
    lines.append(f"- 最常听歌的时段：{TIME_NAMES[lang][peak]}，占 {_pct(tod[peak] / total)}" if zh
                 else f"- Favourite time: {TIME_NAMES[lang][peak]}, {_pct(tod[peak] / total)} of plays")
    if s["peak_hour"] is not None:
        lines.append(f"- 高峰时刻：{s['peak_hour']} 点" if zh else f"- Peak hour: {s['peak_hour']}:00")
    new = s["new_artists"]
    if new is not None:
        names = ("、" if zh else ", ").join(a["name"] for a in new["top"][:3])
        lines.append((f"- 新发现艺人：{new['count']} 位" + (f"，听得最多的是 {names}" if names else "")) if zh
                     else (f"- New artists: {new['count']}" + (f", most played: {names}" if names else "")))
    lines.append("")
    return lines


# --- films --------------------------------------------------------------

def _film_roasts(s: dict[str, Any], zh: bool) -> list[str]:
    out: list[str] = []
    if not s["total_films"]:
        return out
    avg, persona = s["average_rating"], s["rating_persona"]
    if persona == "generous":
        out.append(f"平均给 {avg:g} 星，你是来做慈善的吧。" if zh else f"An average of {avg:g} stars. Is this a charity?")
    elif persona == "harsh":
        out.append(f"平均只给 {avg:g} 星，在你这里拿高分，比拿奖还难。" if zh
                   else f"An average of {avg:g} stars. Getting a high score from you is harder than winning an award.")
    elif persona == "polarized":
        out.append("打分不是神作就是烂片，你的情绪没有中间档。" if zh else "Every film is either a masterpiece or garbage. No middle gear.")
    elif persona == "moderate":
        out.append(f"平均 {avg:g} 星，四平八稳，像一份标准影评模板。" if zh
                   else f"An average of {avg:g} stars. Safe, steady, a template review.")
    if s["rewatches"] >= 2:
        out.append(f"重看了 {s['rewatches']} 部，新片是不会自己看自己的。" if zh
                   else f"{s['rewatches']} rewatches. New films don't watch themselves.")
    if s["lowest"]:
        f = s["lowest"][0]
        out.append(f"{_film_name(f, zh)} 只拿到 {f['rating']:g} 星，那为什么还看完了？" if zh
                   else f"{_film_name(f, zh)} got {f['rating']:g} stars. So why did you finish it?")
    return out


def _films_section(s: dict[str, Any], lang: str) -> list[str]:
    zh = lang == "zh"
    total = s["total_films"]
    lines = ["## 🎬 观影" if zh else "## 🎬 Watching", ""]
    if total == 0:
        lines += ["这个月 Letterboxd 日记里一部片都没有。只点「看过」不记日记的片，RSS 抓不到。" if zh
                  else "No films in your Letterboxd diary this month. Films only marked as watched, without a diary entry, don't show up.", ""]
        return lines
    parts = [f"这个月你看了 **{total}** 部片" if zh else f"You logged **{total}** films"]
    if s["rewatches"]:
        parts.append(f"其中重看 {s['rewatches']} 部" if zh else f"{s['rewatches']} of them rewatches")
    if s["average_rating"] is not None:
        parts.append(f"平均评分 **{s['average_rating']:g}** 星" if zh else f"average rating **{s['average_rating']:g}** stars")
    tm = s["tmdb"]
    if tm and tm["runtime_minutes"]:
        parts.append(f"总片长约 {tm['runtime_minutes'] / 60:.0f} 小时" if zh else f"about {tm['runtime_minutes'] / 60:.0f} hours of film")
    lines += [("，".join(parts) + "。") if zh else (", ".join(parts) + "."), ""]

    if s["rating_persona"]:
        lines.append(f"- 评分人格：{PERSONAS[lang][s['rating_persona']]}" if zh else f"- Rating persona: {PERSONAS[lang][s['rating_persona']]}")
    if s["highest"]:
        names = ("、" if zh else ", ").join(_film_name(f, zh) for f in s["highest"])
        lines.append(f"- 最高分 {stars(s['highest'][0]['rating'])}：{names}" if zh
                     else f"- Top rated {stars(s['highest'][0]['rating'])}: {names}")
    if s["lowest"]:
        names = ("、" if zh else ", ").join(_film_name(f, zh) for f in s["lowest"])
        lines.append(f"- 最低分 {stars(s['lowest'][0]['rating'])}：{names}" if zh
                     else f"- Lowest rated {stars(s['lowest'][0]['rating'])}: {names}")
    if s["decades"]:
        dec = ("、" if zh else ", ").join(f"{k} {n} 部" if zh else f"{k}: {n}" for k, n in s["decades"].items())
        lines.append(f"- 年代分布：{dec}" if zh else f"- Decades: {dec}")
    if tm:
        if tm["top_genres"]:
            g = ("、" if zh else ", ").join(f"{x['name']} {x['films']}" for x in tm["top_genres"])
            lines.append(f"- 类型：{g}" if zh else f"- Genres: {g}")
        if tm["top_countries"]:
            c = ("、" if zh else ", ").join(f"{x['code']} {x['films']}" for x in tm["top_countries"])
            lines.append(f"- 国家和地区：{c}" if zh else f"- Countries: {c}")
        if tm["top_directors"] and tm["top_directors"][0]["films"] >= 2:
            d = tm["top_directors"][0]
            lines.append(f"- 本月最常见导演：{d['name']}，{d['films']} 部" if zh else f"- Director of the month: {d['name']}, {d['films']} films")
    lines.append("")
    return lines


# --- whole email --------------------------------------------------------

def render_email(s: dict[str, Any], language: str, tone: str) -> str:
    zh = language == "zh"
    month = s["month"]
    music, films = s.get("music"), s.get("films")
    y, m = month.split("-")
    what = "和".join(w for w, on in (("听歌", music is not None), ("观影", films is not None)) if on)
    lines = [f"# {y} 年 {int(m)} 月影音报告" if zh else f"# Your {month} in music and film", "",
             f"以下是你 {int(m)} 月的{what}总结。" if zh else "Here is your summary for the month.", ""]

    roasts: list[str] = []
    if s.get("thin"):
        n_l = music["total_listens"] if music else 0
        n_f = films["total_films"] if films else 0
        bits = []
        if music:
            bits.append(f"{n_l} 首歌" if zh else f"{n_l} tracks")
        if films:
            bits.append(f"{n_f} 部片" if zh else f"{n_f} films")
        what = ("、" if zh else " and ").join(bits)
        lines += [(f"这是一个稀薄月：整个月只有 {what}。数据太少，总结起来也很快。" if zh
                   else f"A thin month: just {what} all month. Not much to go on."), ""]
        roasts.append("是闭关修炼去了，还是忘了开同步？下个月请多给点素材。" if zh
                      else "Were you on a retreat, or did the sync break? Give me more material next month.")

    if music is not None:
        lines += _music_section(music, language)
        roasts += _music_roasts(music, zh)
    if films is not None:
        lines += _films_section(films, language)
        roasts += _film_roasts(films, zh)

    if roasts:
        lines += ["## 几点观察" if zh else "## A few observations", ""]
        lines += [f"- {r}" for r in roasts]
        lines.append("")

    lines += [CLOSERS[language][tone], ""]
    notes = []
    if music is not None:
        notes.append("听歌时长按每首歌的实际长度估算，缺长度的按 3.5 分钟算；Spotify 同步到 ListenBrainz 偶尔会漏记。" if zh
                     else "Listening hours are estimated (3.5 min per track when unknown); Spotify sync to ListenBrainz can miss a few plays.")
    if films is not None:
        notes.append("观影只统计 Letterboxd 日记里的条目。" if zh else "Films come from your Letterboxd diary only.")
        if films.get("tmdb"):
            notes.append("影片信息来自 TMDB。" if zh else "Film details from TMDB.")
    lines += [f"<sub>{' '.join(notes)}</sub>", ""]
    return "\n".join(lines)
