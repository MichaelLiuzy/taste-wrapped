"""Monthly listening statistics. Every number the report quotes comes from here."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from taste_wrapped.months import Month
from taste_wrapped.store import earlier_listen_months, listens_path, read_jsonl

TOP_N = 5
# ListenBrainz often lacks durations; assume a typical track length for those.
ASSUMED_TRACK_SECONDS = 210
# A track needs at least this many plays in one day to be crowned 单曲循环之王.
LOOP_KING_MIN_PLAYS = 3
TIME_OF_DAY = (("late_night", 0, 6), ("morning", 6, 12), ("afternoon", 12, 18), ("evening", 18, 24))


def _top(counter: Counter, n: int = TOP_N) -> list[tuple[Any, int]]:
    # Most plays first; ties broken alphabetically so output is stable.
    return sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))[:n]


def compute(listens: list[dict[str, Any]], tz: ZoneInfo, month: Month, earlier_artists: set[str] | None) -> dict[str, Any]:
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
        "month": str(month),
        "timezone": tz.key,
        "total_listens": total,
        "distinct_artists": len(artists),
        "distinct_tracks": len(tracks),
        "top_artists": [{"name": a, "plays": n} for a, n in _top(artists)],
        "top_tracks": [{"track": t, "artist": a, "plays": n} for (t, a), n in _top(tracks)],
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


def compute_month(root: Path, month: Month, tz: ZoneInfo) -> dict[str, Any]:
    listens = read_jsonl(listens_path(root, month))
    earlier = earlier_listen_months(root, month)
    earlier_artists = None
    if earlier:
        earlier_artists = {rec.get("artist") or "?" for m in earlier for rec in read_jsonl(listens_path(root, m))}
    return compute(listens, tz, month, earlier_artists)
