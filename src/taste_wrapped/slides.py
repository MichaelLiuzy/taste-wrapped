"""Slides: one swipeable, phone-first web page per month.

`build_site` writes `<out>/YYYY-MM/index.html` for every month that has a
stats file, plus `<out>/index.html` listing them. Every number on a slide is
read from data/stats/YYYY-MM.json; the words come from the roast your Claude
saved in reports/YYYY-MM/roast.md, and the slides still work (data only, plain
captions) before that file exists.

With a password, each page is encrypted (AES-GCM, key from PBKDF2-SHA256) and
the browser decrypts it after the password is typed, so the hosted files
reveal nothing without it.
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
from pathlib import Path
from typing import Any

from taste_wrapped.report import PERSONAS, stars

PBKDF2_ITERATIONS = 250_000

L = {
    "zh": {
        "title": "{y} 年 {m} 月影音报告",
        "month": "{y} 年 {m} 月",
        "opening": "以下是你 {m} 月的听歌和观影总结。",
        "swipe": "上滑或轻点翻页",
        "music": "听歌",
        "films": "观影",
        "plays": "次播放",
        "artists": "位艺人",
        "tracks": "首不同的歌",
        "hours": "小时（估算）",
        "days": "天在听",
        "top_artists": "Top 5 艺人",
        "top_tracks": "Top 5 歌曲",
        "times": "{n} 次",
        "share": "第一名占全部播放的 {p}",
        "loop": "单曲循环",
        "loop_cap": "{date} 这一天，同一首歌放了",
        "loop_unit": "遍",
        "clock": "一天里什么时候听",
        "peak": "最集中在 {h}:00–{h1}:00，{n} 次",
        "busiest": "听得最多的一天：{date}，{n} 首",
        "new": "新认识的艺人",
        "new_cap": "之前几个月没出现过的艺人",
        "words_music": "关于听歌",
        "words_films": "关于观影",
        "films_n": "部电影",
        "distinct": "部不同的片",
        "rewatch": "重看",
        "liked": "点了喜欢",
        "reviewed": "写了短评",
        "avg": "平均分",
        "persona": "评分人格",
        "dist": "评分分布（{n} 个评分）",
        "high": "最高分",
        "low": "最低分",
        "decades": "年代分布",
        "genres": "类型",
        "directors": "导演",
        "countries": "国家和地区",
        "runtime": "合计片长约 {h} 小时",
        "film_unit": "{n} 部",
        "end": "小结",
        "end_plain": "{m} 月：{parts}。下个月见。",
        "end_music": "{n} 次播放",
        "end_films": "{n} 部电影",
        "thin": "这个月数据不多，所以只有几页。",
        "archive": "影音月报",
        "archive_cap": "每月一份，点开看",
        "pw_title": "这份月报设了密码",
        "pw_hint": "输入密码查看",
        "pw_button": "打开",
        "pw_wrong": "密码不对，再试一次",
        "note": "听歌时长按歌曲长度估算；Spotify 同步到 ListenBrainz 偶尔会漏记。观影只统计 Letterboxd 日记。",
    },
    "en": {
        "title": "{mon} {y} in music and film",
        "month": "{mon} {y}",
        "opening": "Here is your summary for {mon}.",
        "swipe": "Swipe up or tap",
        "music": "Listening",
        "films": "Watching",
        "plays": "plays",
        "artists": "artists",
        "tracks": "different tracks",
        "hours": "hours (estimated)",
        "days": "days with music",
        "top_artists": "Top 5 artists",
        "top_tracks": "Top 5 tracks",
        "times": "{n}",
        "share": "The top artist got {p} of all plays",
        "loop": "On repeat",
        "loop_cap": "On {date}, one track played",
        "loop_unit": "times",
        "clock": "When you listened",
        "peak": "Busiest hour {h}:00–{h1}:00, {n} plays",
        "busiest": "Busiest day: {date}, {n} plays",
        "new": "New artists",
        "new_cap": "Artists not seen in earlier months",
        "words_music": "On listening",
        "words_films": "On watching",
        "films_n": "films",
        "distinct": "distinct films",
        "rewatch": "rewatched",
        "liked": "liked",
        "reviewed": "reviewed",
        "avg": "average",
        "persona": "Rating persona",
        "dist": "Ratings ({n} rated)",
        "high": "Highest",
        "low": "Lowest",
        "decades": "By decade",
        "genres": "Genres",
        "directors": "Directors",
        "countries": "Countries",
        "runtime": "About {h} hours of film",
        "film_unit": "{n}",
        "end": "In short",
        "end_plain": "{mon}: {parts}. See you next month.",
        "end_music": "{n} plays",
        "end_films": "{n} films",
        "thin": "Not much data this month, so just a few slides.",
        "archive": "Monthly reports",
        "archive_cap": "One per month",
        "pw_title": "This report has a password",
        "pw_hint": "Password",
        "pw_button": "Open",
        "pw_wrong": "Wrong password, try again",
        "note": "Listening time is estimated from track lengths; Spotify to ListenBrainz sync sometimes misses plays. Films come from the Letterboxd diary only.",
    },
}

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]

# One background per slide kind, cycling; text stays light on all of them.
THEMES = {
    "cover": ("#1b1530", "#ff8a3d"),
    "music": ("#0f2a2a", "#5ee0b0"),
    "artists": ("#16233f", "#7fb2ff"),
    "tracks": ("#2a1736", "#e58cff"),
    "loop": ("#3a1420", "#ff6b8b"),
    "clock": ("#101c33", "#ffd166"),
    "new": ("#142a1a", "#9be564"),
    "words": ("#f3efe7", "#c2410c"),
    "films": ("#2b1a10", "#ffb347"),
    "ratings": ("#1d1d2e", "#ffcf5c"),
    "extremes": ("#2a1018", "#ff7a7a"),
    "decades": ("#10262e", "#62d0e8"),
    "tmdb": ("#1f1a33", "#b39dff"),
    "end": ("#111111", "#ff8a3d"),
}


def _esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _inline(text: str) -> str:
    """Escape a line of the roast and keep its bold/italic marks as HTML."""
    out = _esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    out = re.sub(r"`([^`]+)`", r"\1", out)
    return out


# --- roast.md -----------------------------------------------------------------

def parse_roast(text: str) -> dict[str, Any]:
    """Split a roast into keyword line, music, films and closing paragraphs.

    Sections are found by their emoji headings (🎧 / 🎬); any other `##`
    section counts as the closing summary. Each paragraph is a list of lines
    (a list block stays one paragraph).
    """
    body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    result: dict[str, Any] = {"keyword": None, "music": [], "films": [], "summary": []}
    section = None
    para: list[str] = []

    def flush() -> None:
        if para and section:
            result[section].append(list(para))
        para.clear()

    for raw in body.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            flush()
            heading = line[3:]
            section = "music" if "🎧" in heading else "films" if "🎬" in heading else "summary"
            continue
        if line.startswith("# ") or line.startswith("<sub"):
            flush()
            continue
        if line.startswith(">"):
            flush()
            quote = line.lstrip("> ").strip()
            quote = re.sub(r"^(本月关键词|本月称号|Keyword of the month|This month)\s*[:：]\s*", "", quote)
            if result["keyword"] is None and quote:
                result["keyword"] = quote
            continue
        if not line:
            flush()
            continue
        if section:
            para.append(line)
    flush()
    return result


LIST_MARK = re.compile(r"^([-*]|\d+\.)\s+")


def _join(lines: list[str]) -> str:
    """Join wrapped lines: no space between CJK characters, one space otherwise."""
    out = lines[0] if lines else ""
    for ln in lines[1:]:
        cjk = re.match(r"[\u3000-\u9fff\uff00-\uffef]", ln) and re.search(r"[\u3000-\u9fff\uff00-\uffef]$", out)
        out += ("" if cjk else " ") + ln
    return out


def _paragraphs_html(paras: list[list[str]]) -> str:
    out = []
    for lines in paras:
        if all(LIST_MARK.match(ln) for ln in lines):
            items = "".join("<li>" + _inline(LIST_MARK.sub("", ln)) + "</li>" for ln in lines)
            out.append(f"<ul>{items}</ul>")
        else:
            out.append(f"<p>{_inline(_join(lines))}</p>")
    return "".join(out)


# --- slides -------------------------------------------------------------------

def _slide(kind: str, inner: str, extra_class: str = "") -> str:
    bg, accent = THEMES[kind]
    cls = f"slide {extra_class}".strip()
    return f'<section class="{cls}" style="--bg:{bg};--accent:{accent}">{inner}</section>'


def _kicker(text: str) -> str:
    return f'<div class="kicker">{_esc(text)}</div>'


def _bars(rows: list[tuple[str, str, int]], tall: bool = False) -> str:
    """Horizontal bars: (label, sublabel, value). Width is relative to the max."""
    top = max((v for _, _, v in rows), default=0) or 1
    out = []
    for i, (label, sub, value) in enumerate(rows):
        width = max(4, round(100 * value / top))
        sub_html = f'<span class="sub">{_esc(sub)}</span>' if sub else ""
        out.append(
            f'<li style="--w:{width}%;--i:{i}"><div class="bar-label"><span class="name">{_esc(label)}</span>{sub_html}</div>'
            f'<div class="bar"><span></span><b>{_esc(value)}</b></div></li>'
        )
    return f'<ol class="bars{" tall" if tall else ""}">{"".join(out)}</ol>'


def _month_names(month: str, lang: str) -> dict[str, str]:
    y, m = month.split("-")
    return {"y": y, "m": str(int(m)), "mon": MONTHS_EN[int(m) - 1]}


def _date(d: str, lang: str) -> str:
    y, m, day = d.split("-")
    return f"{int(m)} 月 {int(day)} 日" if lang == "zh" else f"{MONTHS_EN[int(m) - 1][:3]} {int(day)}"


def _music_slides(s: dict[str, Any], t: dict[str, str], lang: str) -> list[str]:
    total = s["total_listens"]
    if not total:
        return []
    out = []
    hours = round(s["estimated_minutes"] / 60)
    stats_grid = "".join(
        f'<div class="stat"><b>{_esc(v)}</b><span>{_esc(lbl)}</span></div>'
        for v, lbl in ((s["distinct_artists"], t["artists"]), (s["distinct_tracks"], t["tracks"]),
                       (hours, t["hours"]), (s["active_days"], t["days"]))
    )
    out.append(_slide("music", f'{_kicker("🎧 " + t["music"])}<div class="hero"><b class="count" data-n="{total}">{total}</b>'
                               f'<span>{_esc(t["plays"])}</span></div><div class="grid">{stats_grid}</div>'))

    if s["top_artists"]:
        rows = [(a["name"], "", a["plays"]) for a in s["top_artists"]]
        share = str(round(s["top_artist_share"] * 100)) + "%"
        cap = f'<p class="cap">{_esc(t["share"].format(p=share))}</p>'
        out.append(_slide("artists", f'{_kicker(t["top_artists"])}{_bars(rows)}{cap}'))
    if s["top_tracks"]:
        rows = [(x["track"], x["artist"], x["plays"]) for x in s["top_tracks"]]
        out.append(_slide("tracks", f'{_kicker(t["top_tracks"])}{_bars(rows, tall=True)}'))

    king = s.get("loop_king")
    if king:
        out.append(_slide("loop", f'{_kicker("🔁 " + t["loop"])}<p class="cap">{_esc(t["loop_cap"].format(date=_date(king["date"], lang)))}</p>'
                                  f'<div class="hero"><b class="count" data-n="{king["plays"]}">{king["plays"]}</b><span>{_esc(t["loop_unit"])}</span></div>'
                                  f'<div class="big-title">{_esc(king["track"])}</div><div class="muted">{_esc(king["artist"])}</div>'))

    hours_arr = s.get("hours") or []
    if any(hours_arr):
        top = max(hours_arr) or 1
        cols = "".join(
            f'<div class="col{" peak" if h == s.get("peak_hour") else ""}" style="--h:{max(2, round(100 * n / top))}%;--i:{h}" title="{h}:00 · {n}"></div>'
            for h, n in enumerate(hours_arr)
        )
        ticks = "".join(f"<span>{h}</span>" for h in (0, 6, 12, 18, 23))
        lines = []
        if s.get("peak_hour") is not None:
            ph = s["peak_hour"]
            lines.append(t["peak"].format(h=ph, h1=(ph + 1) % 24 or 24, n=hours_arr[ph]))
        if s.get("busiest_day"):
            lines.append(t["busiest"].format(date=_date(s["busiest_day"]["date"], lang), n=s["busiest_day"]["plays"]))
        caps = "".join(f'<p class="cap">{_esc(x)}</p>' for x in lines)
        out.append(_slide("clock", f'{_kicker("🕘 " + t["clock"])}<div class="clock">{cols}</div><div class="ticks">{ticks}</div>{caps}'))

    new = s.get("new_artists")
    if new and new.get("count"):
        rows = [(a["name"], "", a["plays"]) for a in new.get("top", [])]
        out.append(_slide("new", f'{_kicker("✨ " + t["new"])}<div class="hero"><b class="count" data-n="{new["count"]}">{new["count"]}</b>'
                                 f'<span>{_esc(t["artists"])}</span></div><p class="cap">{_esc(t["new_cap"])}</p>{_bars(rows) if rows else ""}'))
    return out


def _film_line(f: dict[str, Any], lang: str) -> str:
    name = f"《{f['title']}》" if lang == "zh" else f["title"]
    year = f" ({f['year']})" if f.get("year") else ""
    return f'<li><span class="name">{_esc(name)}{_esc(year)}</span><span class="sub">{_esc(_date(f["date"], lang)) if f.get("date") else ""}</span></li>'


def _film_slides(s: dict[str, Any], t: dict[str, str], lang: str) -> list[str]:
    total = s["total_films"]
    if not total:
        return []
    out = []
    grid_items = [(s["distinct_films"], t["distinct"]),
                  (s["rewatches"], t["rewatch"]), (s["liked"], t["liked"]), (s["reviewed"], t["reviewed"])]
    grid = "".join(f'<div class="stat"><b>{_esc(v)}</b><span>{_esc(lbl)}</span></div>' for v, lbl in grid_items)
    out.append(_slide("films", f'{_kicker("🎬 " + t["films"])}<div class="hero"><b class="count" data-n="{total}">{total}</b>'
                               f'<span>{_esc(t["films_n"])}</span></div><div class="grid">{grid}</div>'))

    dist = s.get("rating_distribution") or {}
    if dist:
        persona = PERSONAS[lang].get(s.get("rating_persona") or "", "")
        top = max(dist.values()) or 1
        cols = []
        for i, half in enumerate(range(1, 11)):
            key = f"{half / 2:g}"
            n = dist.get(key, 0)
            cols.append(f'<div class="rcol" style="--h:{max(2, round(100 * n / top)) if n else 0}%;--i:{i}"><b>{n or ""}</b><span></span><i>{key}</i></div>')
        head = (f'<div class="hero small"><b>{s["average_rating"]:.2f}</b><span>{_esc(t["avg"])} ★</span></div>'
                if s.get("average_rating") is not None else "")
        persona_html = f'<div class="pill">{_esc(t["persona"])} · {_esc(persona)}</div>' if persona else ""
        out.append(_slide("ratings", f'{_kicker("⭐ " + t["dist"].format(n=s["rated"]))}{head}{persona_html}<div class="ratings">{"".join(cols)}</div>'))

    if s.get("highest"):
        hi = s["highest"]
        block = (f'<div class="ext"><div class="ext-head">{_esc(t["high"])} <span class="stars">{_esc(stars(hi[0]["rating"]))}</span></div>'
                 f'<ul class="films">{"".join(_film_line(f, lang) for f in hi)}</ul></div>')
        if s.get("lowest"):
            lo = s["lowest"]
            block += (f'<div class="ext low"><div class="ext-head">{_esc(t["low"])} <span class="stars">{_esc(stars(lo[0]["rating"]))}</span></div>'
                      f'<ul class="films">{"".join(_film_line(f, lang) for f in lo)}</ul></div>')
        out.append(_slide("extremes", f'{_kicker("↕ " + t["high"] + " / " + t["low"])}{block}'))

    if s.get("decades"):
        rows = [(k, "", v) for k, v in s["decades"].items()]
        out.append(_slide("decades", f'{_kicker("🗓 " + t["decades"])}{_bars(rows)}'))

    tm = s.get("tmdb")
    if tm and (tm.get("top_genres") or tm.get("top_directors")):
        parts = []
        if tm.get("top_genres"):
            parts.append(f'<h3>{_esc(t["genres"])}</h3>' + _bars([(g["name"], "", g["films"]) for g in tm["top_genres"]]))
        if tm.get("top_directors"):
            parts.append(f'<h3>{_esc(t["directors"])}</h3><ul class="films">' + "".join(
                f'<li><span class="name">{_esc(d["name"])}</span><span class="sub">{_esc(t["film_unit"].format(n=d["films"]))}</span></li>'
                for d in tm["top_directors"]) + "</ul>")
        if tm.get("top_countries"):
            parts.append(f'<p class="cap">{_esc(t["countries"])}：' + "、".join(
                f'{_esc(c["code"])} {c["films"]}' for c in tm["top_countries"]) + "</p>")
        if tm.get("runtime_minutes"):
            parts.append(f'<p class="cap">{_esc(t["runtime"].format(h=round(tm["runtime_minutes"] / 60)))}</p>')
        out.append(_slide("tmdb", f'{_kicker("🎞 TMDB")}{"".join(parts)}'))
    return out


def _words_slide(title: str, paras: list[list[str]]) -> str:
    return _slide("words", f'{_kicker(title)}<div class="words fit">{_paragraphs_html(paras)}</div>', "light")


def render_month(stats: dict[str, Any], roast: str | None, lang: str = "zh") -> str:
    """Return the full HTML page (unencrypted) for one month."""
    lang = lang if lang in L else "zh"
    t = L[lang]
    month = stats["month"]
    names = _month_names(month, lang)
    title = t["title"].format(**names)
    words = parse_roast(roast) if roast else {"keyword": None, "music": [], "films": [], "summary": []}
    music, films = stats.get("music"), stats.get("films")

    slides = []
    keyword = words["keyword"]
    cover = (f'<div class="kicker">{_esc(t["month"].format(**names))}</div>'
             f'<h1>{_esc(keyword) if keyword else _esc(t["opening"].format(**names))}</h1>'
             + (f'<p class="cap">{_esc(t["opening"].format(**names))}</p>' if keyword else "")
             + (f'<p class="cap">{_esc(t["thin"])}</p>' if stats.get("thin") else "")
             + f'<div class="swipe">{_esc(t["swipe"])} ↑</div>')
    slides.append(_slide("cover", cover, "cover"))

    if music:
        slides += _music_slides(music, t, lang)
        if words["music"]:
            slides.append(_words_slide(t["words_music"], words["music"]))
    if films:
        slides += _film_slides(films, t, lang)
        if words["films"]:
            slides.append(_words_slide(t["words_films"], words["films"]))

    if words["summary"]:
        end_inner = f'{_kicker(t["end"])}<div class="words fit end-words">{_paragraphs_html(words["summary"])}</div>'
    else:
        parts = []
        if music and music.get("total_listens"):
            parts.append(t["end_music"].format(n=music["total_listens"]))
        if films and films.get("total_films"):
            parts.append(t["end_films"].format(n=films["total_films"]))
        sep = "，" if lang == "zh" else ", "
        end_inner = f'{_kicker(t["end"])}<h1>{_esc(t["end_plain"].format(parts=sep.join(parts) or "—", **names))}</h1>'
    end_inner += f'<p class="note">{_esc(t["note"])}</p>'
    slides.append(_slide("end", end_inner, "end"))

    return _page(title, lang, "".join(slides), len(slides))


def render_index(months: list[str], lang: str = "zh") -> str:
    lang = lang if lang in L else "zh"
    t = L[lang]
    items = "".join(
        f'<li><a href="{m}/">{_esc(t["month"].format(**_month_names(m, lang)))}</a></li>' for m in sorted(months, reverse=True)
    )
    inner = f'{_kicker(t["archive_cap"])}<h1>{_esc(t["archive"])}</h1><ul class="archive">{items}</ul>'
    return _page(t["archive"], lang, _slide("cover", inner, "cover"), 1)


# --- page shell -----------------------------------------------------------------

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:#111;color:#f5f3ef}
body{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Segoe UI",Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased;-webkit-tap-highlight-color:transparent}
.deck{height:100vh;height:100svh;overflow-y:auto;scroll-snap-type:y mandatory;overscroll-behavior:none;scrollbar-width:none}
.deck::-webkit-scrollbar{display:none}
.slide{position:relative;height:100vh;height:100svh;scroll-snap-align:start;scroll-snap-stop:always;background:var(--bg);color:#f5f3ef;display:flex;flex-direction:column;justify-content:center;gap:18px;padding:56px 24px 64px;max-width:560px;margin:0 auto;overflow:hidden}
@media (min-width:600px){.deck{background:#0a0a0a}.slide{border-left:1px solid #222;border-right:1px solid #222}}
.slide.light{color:#1d1a16}
.kicker{font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);font-weight:700}
h1{font-size:clamp(28px,8.5vw,44px);line-height:1.2;font-weight:800;letter-spacing:-.01em}
h3{font-size:14px;color:var(--accent);margin-top:6px}
.cap{font-size:16px;line-height:1.6;opacity:.85}
.muted{font-size:16px;opacity:.7}
.note{position:absolute;left:24px;right:24px;bottom:22px;font-size:11px;line-height:1.5;opacity:.45}
.swipe{position:absolute;left:0;right:0;bottom:28px;text-align:center;font-size:13px;opacity:.6;animation:bob 1.6s ease-in-out infinite}
@keyframes bob{50%{transform:translateY(-6px)}}
.hero{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.hero b{font-size:clamp(72px,26vw,120px);line-height:.95;font-weight:900;color:var(--accent);font-variant-numeric:tabular-nums}
.hero.small b{font-size:clamp(56px,18vw,84px)}
.hero span{font-size:18px;opacity:.85}
.big-title{font-size:clamp(24px,7vw,34px);font-weight:800;line-height:1.25}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.stat{background:rgba(255,255,255,.07);border-radius:14px;padding:14px}
.stat b{display:block;font-size:28px;font-weight:800;font-variant-numeric:tabular-nums}
.stat span{font-size:13px;opacity:.75}
.bars{list-style:none;display:flex;flex-direction:column;gap:14px}
.bar-label{display:flex;flex-direction:column;margin-bottom:6px}
.bar-label .name{font-size:17px;font-weight:700;line-height:1.3;overflow-wrap:anywhere}
.bar-label .sub{font-size:13px;opacity:.65}
.bar{display:flex;align-items:center;gap:10px}
.bar span{display:block;height:12px;border-radius:6px;background:var(--accent);width:0;transition:width .8s cubic-bezier(.2,.8,.2,1) calc(var(--i)*80ms)}
.bar b{font-size:14px;font-variant-numeric:tabular-nums;opacity:.85}
.on .bar span{width:var(--w)}
.bars.tall{gap:12px}.bars.tall .bar-label .name{font-size:16px}
.clock{display:flex;align-items:flex-end;gap:3px;height:42vh;max-height:300px}
.clock .col{flex:1;height:0;background:rgba(255,255,255,.25);border-radius:3px 3px 0 0;transition:height .7s cubic-bezier(.2,.8,.2,1) calc(var(--i)*25ms)}
.clock .col.peak{background:var(--accent)}
.on .clock .col{height:var(--h)}
.ticks{display:flex;justify-content:space-between;font-size:12px;opacity:.6;margin-top:-10px}
.pill{align-self:flex-start;background:var(--accent);color:#1d1a16;border-radius:999px;padding:6px 14px;font-weight:700;font-size:15px}
.ratings{display:flex;align-items:flex-end;gap:5px;height:34vh;max-height:240px}
.rcol{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}
.rcol span{display:block;width:100%;height:0;background:var(--accent);border-radius:4px 4px 0 0;transition:height .7s cubic-bezier(.2,.8,.2,1) calc(var(--i)*50ms)}
.on .rcol span{height:var(--h)}
.rcol b{font-size:13px;margin-bottom:4px}
.rcol i{font-style:normal;font-size:11px;opacity:.6;margin-top:6px}
.ext{background:rgba(255,255,255,.07);border-radius:16px;padding:16px}
.ext-head{font-size:14px;font-weight:700;color:var(--accent);margin-bottom:8px}
.ext.low .ext-head{color:#c9c9c9}
.stars{letter-spacing:.05em}
.films{list-style:none;display:flex;flex-direction:column;gap:8px}
.films li{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.films .name{font-size:18px;font-weight:700;overflow-wrap:anywhere}
.films .sub{font-size:13px;opacity:.65;white-space:nowrap}
.words{font-size:18px;line-height:1.75;overflow:hidden}
.words p+p,.words ul+p,.words p+ul{margin-top:.8em}
.words strong{color:var(--accent)}
.words ul{padding-left:1.2em}
.end-words{font-size:22px;line-height:1.6;font-weight:600}
.archive{list-style:none;display:flex;flex-direction:column;gap:12px}
.archive a{display:block;color:inherit;text-decoration:none;font-size:20px;font-weight:700;background:rgba(255,255,255,.08);border-radius:14px;padding:16px}
.progress{position:fixed;top:0;left:50%;transform:translateX(-50%);width:100%;max-width:560px;display:flex;gap:4px;padding:10px 12px;z-index:5;pointer-events:none}
.progress i{flex:1;height:3px;border-radius:2px;background:rgba(255,255,255,.28)}
.progress i.done{background:rgba(255,255,255,.9)}
.slide>*{opacity:0;transform:translateY(14px);transition:opacity .5s ease,transform .5s ease}
.slide.on>*{opacity:1;transform:none}
.slide.on>*:nth-child(2){transition-delay:.08s}.slide.on>*:nth-child(3){transition-delay:.16s}.slide.on>*:nth-child(4){transition-delay:.24s}.slide.on>*:nth-child(5){transition-delay:.32s}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
.lock{min-height:100vh;min-height:100svh;display:flex;flex-direction:column;justify-content:center;gap:16px;padding:24px;max-width:420px;margin:0 auto}
.lock input{font-size:18px;padding:14px 16px;border-radius:12px;border:1px solid #444;background:#1c1c1c;color:#f5f3ef}
.lock button{font-size:17px;font-weight:700;padding:14px;border-radius:12px;border:0;background:#ff8a3d;color:#1d1a16}
.lock .err{color:#ff8a8a;font-size:14px;min-height:1.2em}
"""

JS = """
(function(){
var deck=document.querySelector('.deck');if(!deck)return;
var slides=[].slice.call(deck.querySelectorAll('.slide'));
var bar=document.querySelector('.progress');
if(bar&&slides.length>1){bar.innerHTML=slides.map(function(){return '<i></i>'}).join('')}else if(bar){bar.remove();bar=null}
function fit(el){var s=parseFloat(getComputedStyle(el).fontSize);var room=el.parentNode.clientHeight-140;while(el.scrollHeight>room&&s>13){s-=1;el.style.fontSize=s+'px'}}
[].forEach.call(document.querySelectorAll('.fit'),fit);
function count(el){var n=+el.getAttribute('data-n');if(!n||el._done)return;el._done=1;var t0=null;function step(t){t0=t0||t;var p=Math.min(1,(t-t0)/700);el.textContent=Math.round(n*(1-Math.pow(1-p,3)));if(p<1)requestAnimationFrame(step)}requestAnimationFrame(step)}
var cur=0;
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting&&e.intersectionRatio>.55){var i=slides.indexOf(e.target);cur=i;e.target.classList.add('on');[].forEach.call(e.target.querySelectorAll('.count'),count);if(bar){[].forEach.call(bar.children,function(d,j){d.classList.toggle('done',j<=i)})}}})},{root:deck,threshold:[.6]});
slides.forEach(function(s){io.observe(s)});
function go(i){i=Math.max(0,Math.min(slides.length-1,i));slides[i].scrollIntoView({behavior:'smooth'})}
deck.addEventListener('click',function(e){if(e.target.closest('a,button,input'))return;var y=e.clientY/window.innerHeight;go(cur+(y<.3?-1:1))});
document.addEventListener('keydown',function(e){if(['ArrowDown','PageDown',' ','ArrowRight'].indexOf(e.key)>=0){e.preventDefault();go(cur+1)}if(['ArrowUp','PageUp','ArrowLeft'].indexOf(e.key)>=0){e.preventDefault();go(cur-1)}});
})();
"""

LOCK_JS = """
(function(){
var f=document.getElementById('lock'),inp=f.querySelector('input'),err=f.querySelector('.err');
var data=Uint8Array.from(atob(document.getElementById('payload').textContent.trim()),function(c){return c.charCodeAt(0)});
var salt=data.slice(0,16),iv=data.slice(16,28),ct=data.slice(28),iter=+f.getAttribute('data-iter');
function open(pw){var enc=new TextEncoder();return crypto.subtle.importKey('raw',enc.encode(pw),'PBKDF2',false,['deriveKey']).then(function(k){return crypto.subtle.deriveKey({name:'PBKDF2',salt:salt,iterations:iter,hash:'SHA-256'},k,{name:'AES-GCM',length:256},false,['decrypt'])}).then(function(key){return crypto.subtle.decrypt({name:'AES-GCM',iv:iv},key,ct)}).then(function(buf){return new TextDecoder().decode(buf)})}
function show(htmlText){document.open();document.write(htmlText);document.close()}
var saved=null;try{saved=sessionStorage.getItem('tw-pw')}catch(e){}
if(saved){open(saved).then(show,function(){})}
f.addEventListener('submit',function(e){e.preventDefault();err.textContent='';var pw=inp.value;open(pw).then(function(h){try{sessionStorage.setItem('tw-pw',pw)}catch(e){}show(h)},function(){err.textContent=f.getAttribute('data-wrong')})});
})();
"""


def _head(title: str, lang: str) -> str:
    return (f'<!doctype html><html lang="{"zh-CN" if lang == "zh" else "en"}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<meta name="robots" content="noindex,nofollow"><meta name="theme-color" content="#111111">'
            f'<title>{_esc(title)}</title><style>{CSS}</style></head>')


def _page(title: str, lang: str, slides_html: str, n: int) -> str:
    return (f'{_head(title, lang)}<body><div class="progress"></div><main class="deck">{slides_html}</main>'
            f'<script>{JS}</script></body></html>')


def encrypt_page(page: str, password: str, lang: str = "zh", salt: bytes | None = None, iv: bytes | None = None) -> str:
    """Wrap a page in a password prompt; the page itself is only stored encrypted."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    lang = lang if lang in L else "zh"
    t = L[lang]
    salt = salt or os.urandom(16)
    iv = iv or os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ITERATIONS).derive(password.encode("utf-8"))
    blob = salt + iv + AESGCM(key).encrypt(iv, page.encode("utf-8"), None)
    payload = base64.b64encode(blob).decode("ascii")
    return (f'{_head(t["pw_title"], lang)}<body>'
            f'<form class="lock" id="lock" data-iter="{PBKDF2_ITERATIONS}" data-wrong="{_esc(t["pw_wrong"])}">'
            f'<h1>🔒 {_esc(t["pw_title"])}</h1>'
            f'<input type="password" autocomplete="current-password" placeholder="{_esc(t["pw_hint"])}" autofocus>'
            f'<button type="submit">{_esc(t["pw_button"])}</button><div class="err"></div></form>'
            f'<script id="payload" type="application/octet-stream">{payload}</script>'
            f'<script>{LOCK_JS}</script></body></html>')


def decrypt_page(locked: str, password: str) -> str:
    """Inverse of encrypt_page (used by tests)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    payload = re.search(r'<script id="payload"[^>]*>([^<]+)</script>', locked).group(1)
    blob = base64.b64decode(payload)
    salt, iv, ct = blob[:16], blob[16:28], blob[28:]
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ITERATIONS).derive(password.encode("utf-8"))
    return AESGCM(key).decrypt(iv, ct, None).decode("utf-8")


def build_site(root: Path, out: Path, lang: str = "zh", password: str | None = None,
               months: list[str] | None = None) -> list[str]:
    """Write <out>/YYYY-MM/index.html for each month with stats, and <out>/index.html.

    Returns the months written.
    """
    stats_dir = root / "data" / "stats"
    available = sorted(p.stem for p in stats_dir.glob("*.json")) if stats_dir.is_dir() else []
    chosen = [m for m in available if months is None or m in months]
    out.mkdir(parents=True, exist_ok=True)

    def write(path: Path, page: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(encrypt_page(page, password, lang) if password else page, encoding="utf-8")

    for month in chosen:
        stats = json.loads((stats_dir / f"{month}.json").read_text(encoding="utf-8"))
        roast_path = root / "reports" / month / "roast.md"
        roast = roast_path.read_text(encoding="utf-8") if roast_path.is_file() else None
        write(out / month / "index.html", render_month(stats, roast, lang))
    write(out / "index.html", render_index(available, lang))
    return chosen
