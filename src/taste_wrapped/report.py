"""Template roast: turns the stats JSON into reports/YYYY-MM/email.md.

No AI in phase 1. Every number printed here is read from the stats dict,
so the report can never disagree with data/stats/YYYY-MM.json.
"""

from __future__ import annotations

from typing import Any

TIME_NAMES = {
    "zh": {"late_night": "深夜（0–6 点）", "morning": "上午（6–12 点）", "afternoon": "下午（12–18 点）", "evening": "晚上（18–24 点）"},
    "en": {"late_night": "late night (0–6)", "morning": "morning (6–12)", "afternoon": "afternoon (12–18)", "evening": "evening (18–24)"},
}

CLOSERS = {
    "zh": {
        "gentle": "总之，耳朵辛苦了，下个月继续。",
        "default": "以上数据仅供参考，你的品味不构成任何投资建议。",
        "savage": "听了这么多，品味还是原地踏步，下个月见。",
    },
    "en": {
        "gentle": "Your ears worked hard this month. See you next month.",
        "default": "Past listening is no guarantee of future taste.",
        "savage": "All that listening and your taste hasn't moved an inch. See you next month.",
    },
}


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _roasts(s: dict[str, Any], lang: str) -> list[str]:
    zh = lang == "zh"
    total = s["total_listens"]
    out: list[str] = []
    top = s["top_artists"][0] if s["top_artists"] else None
    share = s["top_artist_share"]
    if top and share >= 0.25:
        out.append(f"{_pct(share)} 的播放都给了 {top['name']}，建议直接办张年卡。" if zh
                   else f"{_pct(share)} of your plays went to {top['name']}. Just get a season pass.")
    elif top and s["distinct_artists"] >= 50:
        out.append(f"听了 {s['distinct_artists']} 位艺人，雨露均沾，就是没一个走心的。" if zh
                   else f"{s['distinct_artists']} different artists. Spreading yourself thin, no one gets your heart.")
    night = s["time_of_day"]["late_night"]
    if total and night / total >= 0.2:
        out.append(f"{_pct(night / total)} 的歌是在凌晨 0 到 6 点放的，你的睡眠还好吗？" if zh
                   else f"{_pct(night / total)} of your plays were between midnight and 6 am. How's the sleep going?")
    king = s["loop_king"]
    if king:
        out.append(f"{king['date']} 那天你把《{king['track']}》放了 {king['plays']} 遍，那天发生了什么？" if zh
                   else f"On {king['date']} you played \"{king['track']}\" {king['plays']} times. What happened that day?")
    new = s["new_artists"]
    if new is not None and total:
        if new["count"] == 0:
            out.append("这个月一个新艺人都没认识，舒适区住得挺舒服。" if zh
                       else "Not a single new artist this month. Comfort zone, population: you.")
        elif new["count"] >= 20:
            out.append(f"认识了 {new['count']} 位新艺人，耳朵在搞海选。" if zh
                       else f"{new['count']} new artists. Your ears are running auditions.")
    return out


def render_email(s: dict[str, Any], language: str, roast_level: str) -> str:
    zh = language == "zh"
    month = s["month"]
    total = s["total_listens"]
    lines: list[str] = []

    if zh:
        y, m = month.split("-")
        lines.append(f"# {y} 年 {int(m)} 月听歌报告")
    else:
        lines.append(f"# Your listening report for {month}")
    lines.append("")

    if total == 0:
        lines.append("这个月你一首歌都没听，或者 ListenBrainz 没收到任何记录。检查一下 Spotify 有没有断开连接？" if zh
                     else "Zero listens this month, or ListenBrainz never got them. Is Spotify still connected?")
        lines += ["", CLOSERS[language][roast_level], ""]
        return "\n".join(lines)

    hours = s["estimated_minutes"] / 60
    if zh:
        lines.append(f"这个月你听了 **{total}** 首歌，来自 **{s['distinct_artists']}** 位艺人，"
                     f"约 **{hours:.0f}** 小时（估算），有 {s['active_days']} 天在听。")
    else:
        lines.append(f"You played **{total}** tracks by **{s['distinct_artists']}** artists, "
                     f"about **{hours:.0f}** hours (estimated), on {s['active_days']} days.")
    lines.append("")

    lines.append("## Top 5 艺人" if zh else "## Top 5 artists")
    lines.append("")
    for i, a in enumerate(s["top_artists"], 1):
        lines.append(f"{i}. {a['name']} · {a['plays']} 次" if zh else f"{i}. {a['name']} · {a['plays']} plays")
    lines.append("")

    lines.append("## Top 5 歌曲" if zh else "## Top 5 tracks")
    lines.append("")
    for i, t in enumerate(s["top_tracks"], 1):
        lines.append(f"{i}. {t['track']} — {t['artist']} · {t['plays']} 次" if zh
                     else f"{i}. {t['track']} — {t['artist']} · {t['plays']} plays")
    lines.append("")

    lines.append("## 几个数字" if zh else "## A few numbers")
    lines.append("")
    king = s["loop_king"]
    if king:
        lines.append(f"- 单曲循环之王：《{king['track']}》，{king['date']} 一天放了 {king['plays']} 遍" if zh
                     else f"- Loop king: \"{king['track']}\", {king['plays']} plays on {king['date']}")
    if s["busiest_day"]:
        d = s["busiest_day"]
        lines.append(f"- 听得最多的一天：{d['date']}，{d['plays']} 首" if zh else f"- Busiest day: {d['date']}, {d['plays']} plays")
    tod = s["time_of_day"]
    peak_name = max(tod, key=lambda k: tod[k])
    lines.append(f"- 最常听歌的时段：{TIME_NAMES[language][peak_name]}，占 {_pct(tod[peak_name] / total)}" if zh
                 else f"- Favourite time: {TIME_NAMES[language][peak_name]}, {_pct(tod[peak_name] / total)} of plays")
    if s["peak_hour"] is not None:
        lines.append(f"- 高峰时刻：{s['peak_hour']} 点" if zh else f"- Peak hour: {s['peak_hour']}:00")
    new = s["new_artists"]
    if new is not None:
        names = "、".join(a["name"] for a in new["top"][:3]) if zh else ", ".join(a["name"] for a in new["top"][:3])
        if zh:
            lines.append(f"- 新发现艺人：{new['count']} 位" + (f"，听得最多的是 {names}" if names else ""))
        else:
            lines.append(f"- New artists: {new['count']}" + (f", most played: {names}" if names else ""))
    lines.append("")

    roasts = _roasts(s, language)
    if roasts:
        lines.append("## 毒舌时间" if zh else "## Roast")
        lines.append("")
        lines += [f"- {r}" for r in roasts]
        lines.append("")

    lines.append(CLOSERS[language][roast_level])
    lines.append("")
    note = ("时长按每首歌的实际长度估算，缺长度的按 3.5 分钟算；Spotify 同步到 ListenBrainz 偶尔会漏记。" if zh
            else "Hours are estimated from track lengths (3.5 min when unknown); Spotify sync to ListenBrainz can miss a few plays.")
    lines.append(f"<sub>{note}</sub>")
    lines.append("")
    return "\n".join(lines)
