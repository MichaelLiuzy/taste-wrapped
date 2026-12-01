"""Fetch listens from the public ListenBrainz API.

Reading listens needs no token. The API takes either `max_ts` or `min_ts`
per request, so a month is fetched by walking backwards from the month's
end with `max_ts` until the listens are older than the month's start.
Docs: https://listenbrainz.readthedocs.io/en/latest/users/api/core.html
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from taste_wrapped import __version__

API_ROOT = "https://api.listenbrainz.org/1"
PAGE_SIZE = 1000  # the API's maximum `count`
USER_AGENT = f"taste-wrapped/{__version__} (+https://github.com/MichaelLiuzy/taste-wrapped)"

# (url) -> (status, headers, body). Swapped out in tests.
HttpGet = Callable[[str], tuple[int, dict[str, str], bytes]]


class ListenBrainzError(Exception):
    pass


def _urllib_get(url: str) -> tuple[int, dict[str, str], bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read() or b""


def _get_json(url: str, http_get: HttpGet, sleep: Callable[[float], None], attempts: int = 5) -> dict[str, Any]:
    last = ""
    for attempt in range(attempts):
        try:
            status, headers, body = http_get(url)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = f"network error: {exc}"
            sleep(2 ** attempt)
            continue
        if status == 200:
            return json.loads(body)
        if status == 404:
            raise ListenBrainzError("ListenBrainz user not found: check `listenbrainz.username` in config.yaml")
        if status == 429:
            reset = headers.get("X-RateLimit-Reset-In") or headers.get("x-ratelimit-reset-in") or "5"
            last = "rate limited"
            sleep(min(float(reset) + 1, 60))
            continue
        if status >= 500:
            last = f"HTTP {status}"
            sleep(2 ** attempt)
            continue
        raise ListenBrainzError(f"ListenBrainz answered HTTP {status}: {body[:200]!r}")
    raise ListenBrainzError(f"ListenBrainz did not answer after {attempts} tries ({last})")


def normalize(raw: dict[str, Any]) -> dict[str, Any]:
    """Keep the fields the stats need, in a stable shape."""
    meta = raw.get("track_metadata") or {}
    info = meta.get("additional_info") or {}
    mapping = meta.get("mbid_mapping") or {}
    listened_at = int(raw["listened_at"])
    artist = (meta.get("artist_name") or "").strip()
    track = (meta.get("track_name") or "").strip()
    msid = raw.get("recording_msid") or info.get("recording_msid")

    duration_ms = info.get("duration_ms")
    if duration_ms is None and info.get("duration") is not None:
        duration_ms = int(info["duration"]) * 1000
    if duration_ms is not None:
        try:
            duration_ms = int(duration_ms)
        except (TypeError, ValueError):
            duration_ms = None

    key = msid or hashlib.sha1(f"{artist}\x1f{track}".encode()).hexdigest()[:16]
    return {
        "id": f"{listened_at}-{key}",
        "listened_at": listened_at,
        "artist": artist,
        "track": track,
        "release": meta.get("release_name"),
        "duration_ms": duration_ms,
        "recording_msid": msid,
        "recording_mbid": mapping.get("recording_mbid") or info.get("recording_mbid"),
        "artist_mbids": mapping.get("artist_mbids") or info.get("artist_mbids") or [],
    }


def fetch_range(
    username: str,
    start_ts: int,
    end_ts: int,
    *,
    http_get: HttpGet = _urllib_get,
    sleep: Callable[[float], None] = time.sleep,
    page_size: int = PAGE_SIZE,
) -> list[dict[str, Any]]:
    """All listens with start_ts <= listened_at < end_ts, oldest first, de-duplicated."""
    user = urllib.parse.quote(username, safe="")
    found: dict[str, dict[str, Any]] = {}
    # max_ts is exclusive. After each page we step to the oldest timestamp + 1,
    # so listens sharing that second are fetched again (and de-duplicated)
    # rather than skipped.
    max_ts = end_ts
    while True:
        url = f"{API_ROOT}/user/{user}/listens?max_ts={max_ts}&count={page_size}"
        payload = _get_json(url, http_get, sleep).get("payload") or {}
        listens = payload.get("listens") or []
        if not listens:
            break
        before = len(found)
        oldest = max_ts
        for raw in listens:
            item = normalize(raw)
            oldest = min(oldest, item["listened_at"])
            if start_ts <= item["listened_at"] < end_ts:
                found.setdefault(item["id"], item)
        if oldest < start_ts or len(listens) < page_size:
            break
        next_max = oldest + 1 if len(found) > before else oldest
        if next_max >= max_ts:  # a whole page within one second: step past it
            next_max = oldest
        max_ts = next_max
    return sorted(found.values(), key=lambda x: (x["listened_at"], x["id"]))
