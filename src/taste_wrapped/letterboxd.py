"""Read a member's diary from their public Letterboxd RSS feed.

Letterboxd has no open API and its pages must not be scraped, so the RSS
feed (`letterboxd.com/<username>/rss/`) is the only source. It holds only
the latest ~50 diary entries, which is why collect runs daily and keeps
everything it has seen. List posts in the same feed are skipped.
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Callable

from taste_wrapped import __version__

FEED_URL = "https://letterboxd.com/{user}/rss/"
NS = {"lb": "https://letterboxd.com", "tmdb": "https://themoviedb.org"}
USER_AGENT = f"taste-wrapped/{__version__} (+https://github.com/MichaelLiuzy/taste-wrapped)"

HttpGet = Callable[[str], tuple[int, bytes]]


class LetterboxdError(Exception):
    pass


def _urllib_get(url: str) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() or b""


def _text(item: ET.Element, path: str) -> str | None:
    el = item.find(path, NS)
    if el is None or el.text is None:
        return None
    return el.text.strip() or None


def _review_text(description: str | None) -> str | None:
    """The feed's description is HTML: a poster <img>, then the review paragraphs."""
    if not description:
        return None
    body = re.sub(r"<img[^>]*>", "", description)
    body = re.sub(r"</p>\s*<p>", "\n\n", body)
    body = html.unescape(re.sub(r"<[^>]+>", "", body)).strip()
    # Entries without a review carry a stock line instead.
    if not body or re.fullmatch(r"Watched on .+\.", body):
        return None
    return body


def parse_feed(xml_bytes: bytes) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise LetterboxdError(f"Letterboxd feed is not valid XML: {exc}") from exc
    films = []
    for item in root.iter("item"):
        watched = _text(item, "lb:watchedDate")
        title = _text(item, "lb:filmTitle")
        if not watched or not title:
            continue  # a list post, not a diary entry
        guid = _text(item, "guid") or _text(item, "link")
        year = _text(item, "lb:filmYear")
        rating = _text(item, "lb:memberRating")
        tmdb_id = _text(item, "tmdb:movieId")
        films.append({
            "id": guid,
            "watched_date": watched,
            "title": title,
            "year": int(year) if year and year.isdigit() else None,
            "rating": float(rating) if rating else None,
            "rewatch": (_text(item, "lb:rewatch") or "").lower() == "yes",
            "liked": (_text(item, "lb:memberLike") or "").lower() == "yes",
            "tmdb_id": int(tmdb_id) if tmdb_id and tmdb_id.isdigit() else None,
            "link": _text(item, "link"),
            "review": _review_text(_text(item, "description")),
        })
    return sorted(films, key=lambda f: (f["watched_date"], f["id"]))


def fetch_diary(
    username: str,
    *,
    http_get: HttpGet = _urllib_get,
    sleep: Callable[[float], None] = time.sleep,
    attempts: int = 4,
) -> list[dict[str, Any]]:
    url = FEED_URL.format(user=urllib.parse.quote(username, safe=""))
    last = ""
    for attempt in range(attempts):
        try:
            status, body = http_get(url)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = f"network error: {exc}"
        else:
            if status == 200:
                return parse_feed(body)
            if status == 404:
                raise LetterboxdError("Letterboxd user not found or profile not public: check `letterboxd.username`")
            last = f"HTTP {status}"
            if status < 500 and status != 429:
                break
        sleep(2 ** attempt * 2)
    raise LetterboxdError(f"Letterboxd feed unavailable ({last})")
