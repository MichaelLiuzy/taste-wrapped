"""Monthly statistics. Every number the report quotes comes from here.

data/stats/YYYY-MM.json holds a `music` section (ListenBrainz), a `films`
section (Letterboxd, plus TMDB details when available) and a `thin` flag
for months with too little data for a proper roast.
"""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from taste_wrapped.months import Month
from taste_wrapped.store import earlier_listen_months, films_path, listens_path, read_jsonl

TOP_N = 5
# Longer lists so the writer can read the month's taste (genres, languages, scenes),
# not only its top five.
LIST_ARTISTS = 50
LIST_TRACKS = 40
LIST_FILMS = 60
# ListenBrainz often lacks durations; assume a typical track length for those.
ASSUMED_TRACK_SECONDS = 210
# A track needs at least this many plays in one day to be crowned 单曲循环之王.
LOOP_KING_MIN_PLAYS = 3
TIME_OF_DAY = (("late_night", 0, 6), ("morning", 6, 12), ("afternoon", 12, 18), ("evening", 18, 24))


def _top(counter: Counter, n: int = TOP_N) -> list[tuple[Any, int]]:
    # Most plays first; ties broken alphabetically so output is stable.
    return sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))[:n]


def compute_music(listens: list[dict[str, Any]], tz: ZoneInfo, month: Month, earlier_artists: set[str] | None) -> dict[str, Any]:
    total = len(listens)
    artists: Counter = Counter()
    tracks: Counter = Counter()
    per_day_track: Counter = Counter()
    per_day: Counter = Counter()
    hours = [0] * 24
    weekdays = [0] * 7
    first_seen: dict[str, int] = {}
    known_ms = 0
    known_n = 0

    for item in listens:
        local = datetime.fromtimestamp(item["listened_at"], tz)
        artist = item.get("artist") or "?"
        track_key = (item.get("track") or "?", artist)
        day = local.date().isoformat()
        artists[artist] += 1
        tracks[track_key] += 1
        per_day_track[(day, track_key)] += 1
        per_day[day] += 1
        hours[local.hour] += 1
        weekdays[local.weekday()] += 1
        first_seen.setdefault(artist, item["listened_at"])
        if item.get("duration_ms"):
            known_ms += item["duration_ms"]
            known_n += 1

    est_seconds = known_ms / 1000 + (total - known_n) * ASSUMED_TRACK_SECONDS

    loop_king = None
    if per_day_track:
        (day, (track, artist)), plays = _top(per_day_track, 1)[0]
        if plays >= LOOP_KING_MIN_PLAYS:
            loop_king = {"track": track, "artist": artist, "date": day, "plays": plays}

    busiest_day = None
    if per_day:
        day, plays = _top(per_day, 1)[0]
        busiest_day = {"date": day, "plays": plays}

    if earlier_artists is None:
        new_artists = None  # no earlier months on file, so "new" means nothing yet
    else:
        fresh = Counter({a: n for a, n in artists.items() if a not in earlier_artists})
        new_artists = {
            "count": len(fresh),
            "top": [{"name": a, "plays": n} for a, n in _top(fresh)],
        }

    return {
        "total_listens": total,
        "distinct_artists": len(artists),
        "distinct_tracks": len(tracks),
        "top_artists": [{"name": a, "plays": n} for a, n in _top(artists)],
        "top_tracks": [{"track": t, "artist": a, "plays": n} for (t, a), n in _top(tracks)],
        "artist_list": [{"name": a, "plays": n} for a, n in _top(artists, LIST_ARTISTS)],
        "track_list": [{"track": t, "artist": a, "plays": n} for (t, a), n in _top(tracks, LIST_TRACKS)],
        "top_artist_share": round(_top(artists, 1)[0][1] / total, 3) if total else 0,
        "loop_king": loop_king,
        "busiest_day": busiest_day,
        "active_days": len(per_day),
        "hours": hours,
        "peak_hour": max(range(24), key=lambda h: (hours[h], -h)) if total else None,
        "time_of_day": {name: sum(hours[lo:hi]) for name, lo, hi in TIME_OF_DAY},
        "weekdays": weekdays,
        "new_artists": new_artists,
        "estimated_minutes": round(est_seconds / 60),
        "duration_known_share": round(known_n / total, 3) if total else 0,
    }


# Thresholds below which a month counts as "thin" (稀薄月).
THIN_LISTENS = 30
THIN_FILMS = 3
MIN_RATED_FOR_PERSONA = 3


def _persona(ratings: list[float]) -> str | None:
    """评分人格: how this person hands out stars."""
    if len(ratings) < MIN_RATED_FOR_PERSONA:
        return None
    avg = statistics.fmean(ratings)
    spread = statistics.pstdev(ratings)
    if spread >= 1.2:
        return "polarized"
    if avg >= 4.0:
        return "generous"
    if avg <= 2.5:
        return "harsh"
    return "moderate"


def _film_ref(f: dict[str, Any]) -> dict[str, Any]:
    return {"title": f["title"], "year": f.get("year"), "rating": f.get("rating"), "date": f["watched_date"]}


def compute_films(films: list[dict[str, Any]], tmdb_cache: dict[str, Any] | None) -> dict[str, Any]:
    rated = [f for f in films if f.get("rating") is not None]
    ratings = [f["rating"] for f in rated]
    out: dict[str, Any] = {
        "total_films": len(films),
        "distinct_films": len({(f["title"], f.get("year")) for f in films}),
        "rewatches": sum(1 for f in films if f.get("rewatch")),
        "liked": sum(1 for f in films if f.get("liked")),
        "reviewed": sum(1 for f in films if f.get("review")),
        "rated": len(rated),
        "average_rating": round(statistics.fmean(ratings), 2) if ratings else None,
        "rating_distribution": {f"{k:g}": n for k, n in sorted(Counter(ratings).items())},
        "rating_persona": _persona(ratings),
        "highest": [],
        "lowest": [],
        "decades": {},
        "busiest_day": None,
        "tmdb": None,
        "entries": [dict(_film_ref(f), liked=bool(f.get("liked")), rewatch=bool(f.get("rewatch")))
                    for f in sorted(films, key=lambda f: f["watched_date"])[:LIST_FILMS]],
    }
    if ratings:
        hi, lo = max(ratings), min(ratings)
        out["highest"] = [_film_ref(f) for f in rated if f["rating"] == hi][:3]
        if lo < hi:
            out["lowest"] = [_film_ref(f) for f in rated if f["rating"] == lo][:3]
    decades = Counter(f"{f['year'] // 10 * 10}s" for f in films if f.get("year"))
    out["decades"] = dict(sorted(decades.items()))
    per_day = Counter(f["watched_date"] for f in films)
    if per_day:
        day, n = _top(per_day, 1)[0]
        out["busiest_day"] = {"date": day, "films": n}

    if tmdb_cache:
        details = [tmdb_cache.get(str(f.get("tmdb_id"))) for f in films]
        details = [d for d in details if d]
        if details:
            genres = Counter(g for d in details for g in d.get("genres") or [])
            directors = Counter(n for d in details for n in d.get("directors") or [])
            countries = Counter(c for d in details for c in d.get("countries") or [])
            runtimes = [d["runtime"] for d in details if d.get("runtime")]
            out["tmdb"] = {
                "films_with_details": len(details),
                "top_genres": [{"name": k, "films": n} for k, n in _top(genres)],
                "top_directors": [{"name": k, "films": n} for k, n in _top(directors, 3)],
                "top_countries": [{"code": k, "films": n} for k, n in _top(countries)],
                "runtime_minutes": sum(runtimes),
            }
    return out


def compute_month(
    root: Path,
    month: Month,
    tz: ZoneInfo,
    *,
    music: bool = True,
    films: bool = True,
    tmdb_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    music_stats = None
    if music:
        listens = read_jsonl(listens_path(root, month))
        earlier = earlier_listen_months(root, month)
        earlier_artists = None
        if earlier:
            earlier_artists = {rec.get("artist") or "?" for m in earlier for rec in read_jsonl(listens_path(root, m))}
        music_stats = compute_music(listens, tz, month, earlier_artists)
    film_stats = compute_films(read_jsonl(films_path(root, month)), tmdb_cache) if films else None

    n_listens = music_stats["total_listens"] if music_stats else 0
    n_films = film_stats["total_films"] if film_stats else 0
    return {
        "month": str(month),
        "timezone": tz.key,
        "music": music_stats,
        "films": film_stats,
        "thin": n_listens < THIN_LISTENS and n_films < THIN_FILMS,
    }
