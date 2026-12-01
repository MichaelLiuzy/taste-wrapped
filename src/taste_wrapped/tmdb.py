"""Optional film details from TMDB: genres, directors, runtime, countries.

Used only when a TMDB key is set (the TMDB_API_KEY secret, either a v3 API
key or a v4 read access token). Results are cached in data/tmdb/movies.json
so each film is looked up once. Without a key the related stats are left out.
This product uses the TMDB API but is not endorsed or certified by TMDB.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from taste_wrapped import __version__

API_ROOT = "https://api.themoviedb.org/3"
USER_AGENT = f"taste-wrapped/{__version__} (+https://github.com/MichaelLiuzy/taste-wrapped)"

HttpGet = Callable[[str, dict[str, str]], tuple[int, bytes]]


def cache_path(root: Path) -> Path:
    return root / "data" / "tmdb" / "movies.json"


def load_cache(root: Path) -> dict[str, Any]:
    path = cache_path(root)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _urllib_get(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() or b""


def _request(movie_id: int, key: str, language: str) -> tuple[str, dict[str, str]]:
    params = {"append_to_response": "credits", "language": "zh-CN" if language == "zh" else "en-US"}
    headers = {}
    if key.startswith("eyJ"):  # v4 read access token (a JWT)
        headers["Authorization"] = f"Bearer {key}"
    else:
        params["api_key"] = key
    return f"{API_ROOT}/movie/{movie_id}?{urllib.parse.urlencode(params)}", headers


def slim(movie: dict[str, Any]) -> dict[str, Any]:
    crew = (movie.get("credits") or {}).get("crew") or []
    return {
        "title": movie.get("title"),
        "genres": [g["name"] for g in movie.get("genres") or []],
        "directors": [c["name"] for c in crew if c.get("job") == "Director"],
        "runtime": movie.get("runtime") or None,
        "countries": [c.get("iso_3166_1") for c in movie.get("production_countries") or []],
        "original_language": movie.get("original_language"),
    }


def enrich(
    root: Path,
    tmdb_ids: list[int],
    key: str,
    language: str,
    *,
    http_get: HttpGet = _urllib_get,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Look up ids missing from the cache. Returns how many were added.

    A failed lookup is skipped (and retried on the next run), never fatal:
    TMDB only adds detail to the report.
    """
    cache = load_cache(root)
    added = 0
    for movie_id in sorted({i for i in tmdb_ids if i} - {int(k) for k in cache}):
        url, headers = _request(movie_id, key, language)
        for attempt in range(3):
            try:
                status, body = http_get(url, headers)
            except (urllib.error.URLError, TimeoutError, OSError):
                status, body = 0, b""
            if status == 200:
                cache[str(movie_id)] = slim(json.loads(body))
                added += 1
                break
            if status == 401:
                raise PermissionError("TMDB rejected the key in TMDB_API_KEY")
            if status in (0, 429) or status >= 500:
                sleep(2 ** attempt)
                continue
            break  # 404 and the like: skip this film
    if added:
        path = cache_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return added
