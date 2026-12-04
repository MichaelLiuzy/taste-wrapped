import json

import pytest

from taste_wrapped import cli, letterboxd, tmdb
from taste_wrapped.letterboxd import LetterboxdError, fetch_diary, parse_feed
from taste_wrapped.report import render_email, stars
from taste_wrapped.stats import compute_films

FEED = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:letterboxd="https://letterboxd.com" xmlns:tmdb="https://themoviedb.org"
     xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel><title>Letterboxd - Alice</title>
{items}
</channel></rss>"""

ITEM = """<item>
  <title>{title}, {year} - ★★★½</title>
  <link>https://letterboxd.com/alice/film/{slug}/</link>
  <guid isPermaLink="false">letterboxd-review-{gid}</guid>
  <pubDate>Mon, 3 Nov 2026 12:00:00 +1300</pubDate>
  <letterboxd:watchedDate>{date}</letterboxd:watchedDate>
  <letterboxd:rewatch>{rewatch}</letterboxd:rewatch>
  <letterboxd:filmTitle>{title}</letterboxd:filmTitle>
  <letterboxd:filmYear>{year}</letterboxd:filmYear>
  {rating}
  <letterboxd:memberLike>Yes</letterboxd:memberLike>
  <tmdb:movieId>{tmdb}</tmdb:movieId>
  <description><![CDATA[<p><img src="https://a.ltrbxd.com/x.jpg"/></p> <p>{review}</p>]]></description>
  <dc:creator>Alice</dc:creator>
</item>"""

LIST_ITEM = """<item><title>My list</title><link>https://letterboxd.com/alice/list/x/</link>
  <guid isPermaLink="false">letterboxd-list-9</guid><description>a list</description></item>"""


def item(gid, title, date, rating=3.5, year=2020, rewatch="No", tmdb_id=100, review="Loved it &amp; more."):
    r = f"<letterboxd:memberRating>{rating}</letterboxd:memberRating>" if rating is not None else ""
    return ITEM.format(gid=gid, title=title, slug=title.lower(), date=date, rating=r, year=year,
                       rewatch=rewatch, tmdb=tmdb_id, review=review)


def feed(*items):
    return FEED.format(items="\n".join(items)).encode()


SAMPLE = feed(
    item(1, "Alpha", "2026-11-02", rating=5.0, tmdb_id=1),
    item(2, "Beta", "2026-11-02", rating=1.5, year=1994, tmdb_id=2),
    item(3, "Gamma", "2026-11-20", rating=None, rewatch="Yes", tmdb_id=3, review="Watched on Thursday November 20, 2026."),
    item(4, "Delta", "2026-10-31", rating=4.0, year=1975, tmdb_id=4),
    LIST_ITEM,
)


def test_parse_feed():
    films = parse_feed(SAMPLE)
    assert [f["title"] for f in films] == ["Delta", "Alpha", "Beta", "Gamma"]  # by watched date; list skipped
    a = next(f for f in films if f["title"] == "Alpha")
    assert a == {
        "id": "letterboxd-review-1", "watched_date": "2026-11-02", "title": "Alpha", "year": 2020,
        "rating": 5.0, "rewatch": False, "liked": True, "tmdb_id": 1,
        "link": "https://letterboxd.com/alice/film/alpha/", "review": "Loved it & more.",
    }
    g = next(f for f in films if f["title"] == "Gamma")
    assert g["rating"] is None and g["rewatch"] is True and g["review"] is None
    with pytest.raises(LetterboxdError):
        parse_feed(b"<not xml")


def test_fetch_errors():
    with pytest.raises(LetterboxdError, match="not found"):
        fetch_diary("x", http_get=lambda url: (404, b""), sleep=lambda s: None)
    calls = []
    def flaky(url):
        calls.append(url)
        return (503, b"") if len(calls) == 1 else (200, SAMPLE)
    assert len(fetch_diary("alice", http_get=flaky, sleep=lambda s: None)) == 4
    assert calls[0] == "https://letterboxd.com/alice/rss/"


def test_film_stats_and_tmdb():
    films = [f for f in parse_feed(SAMPLE) if f["watched_date"].startswith("2026-11")]
    cache = {"1": {"genres": ["Drama"], "directors": ["Ann"], "runtime": 100, "countries": ["FR"]},
             "2": {"genres": ["Drama", "Comedy"], "directors": ["Ann"], "runtime": 90, "countries": ["US"]}}
    s = compute_films(films, cache)
    assert (s["total_films"], s["rewatches"], s["rated"], s["average_rating"]) == (3, 1, 2, 3.25)
    assert s["rating_persona"] is None  # fewer than 3 rated
    assert [f["title"] for f in s["highest"]] == ["Alpha"] and [f["title"] for f in s["lowest"]] == ["Beta"]
    assert s["decades"] == {"1990s": 1, "2020s": 2}
    assert s["busiest_day"] == {"date": "2026-11-02", "films": 2}
    assert s["tmdb"]["top_genres"][0] == {"name": "Drama", "films": 2}
    assert s["tmdb"]["top_directors"] == [{"name": "Ann", "films": 2}]
    assert s["tmdb"]["runtime_minutes"] == 190
    assert compute_films(films, None)["tmdb"] is None
    entries = s["entries"]
    assert len(entries) == 3 and [e["date"] for e in entries] == sorted(e["date"] for e in entries)
    assert {"title", "year", "rating", "date", "liked", "rewatch"} <= set(entries[0])


@pytest.mark.parametrize("ratings, persona", [
    ([4.5, 4.0, 5.0], "generous"), ([2.0, 2.5, 1.5], "harsh"), ([5.0, 0.5, 5.0, 1.0], "polarized"), ([3.0, 3.5, 3.0], "moderate"),
])
def test_rating_persona(ratings, persona):
    films = [{"id": str(i), "title": f"F{i}", "watched_date": "2026-11-01", "rating": r} for i, r in enumerate(ratings)]
    assert compute_films(films, None)["rating_persona"] == persona


def test_stars():
    assert stars(3.5) == "★★★½" and stars(5.0) == "★★★★★" and stars(0.5) == "½"


def test_tmdb_enrich_caches_and_picks_auth(tmp_path):
    seen = []
    def get(url, headers):
        seen.append((url, headers))
        movie_id = int(url.split("/movie/")[1].split("?")[0])
        if movie_id == 404:
            return 404, b"{}"
        return 200, json.dumps({"title": "T", "runtime": 99, "genres": [{"name": "剧情"}],
                                "production_countries": [{"iso_3166_1": "CN"}],
                                "credits": {"crew": [{"job": "Director", "name": "D"}, {"job": "Writer", "name": "W"}]}}).encode()
    assert tmdb.enrich(tmp_path, [1, 404, 1], "v3key", "zh", http_get=get, sleep=lambda s: None) == 1
    assert "api_key=v3key" in seen[0][0] and "language=zh-CN" in seen[0][0]
    assert tmdb.load_cache(tmp_path)["1"]["directors"] == ["D"]
    seen.clear()
    assert tmdb.enrich(tmp_path, [1, 2], "eyJtoken", "en", http_get=get, sleep=lambda s: None) == 1
    assert len(seen) == 1 and seen[0][1] == {"Authorization": "Bearer eyJtoken"}
    with pytest.raises(PermissionError):
        tmdb.enrich(tmp_path, [3], "bad", "en", http_get=lambda u, h: (401, b""), sleep=lambda s: None)


# --- CLI end to end -----------------------------------------------------

@pytest.fixture
def repo(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "letterboxd:\n  username: alice\ntimezone: Asia/Shanghai\nlanguage: zh\n", encoding="utf-8")
    return tmp_path


def test_cli_collect_films_then_thin_report(repo, monkeypatch, capsys):
    monkeypatch.setattr(cli, "fetch_diary", lambda user: parse_feed(SAMPLE))
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    root = ["--root", str(repo)]
    assert cli.main(root + ["collect"]) == 0
    out = capsys.readouterr().out
    assert "Letterboxd 2026-11: 3 diary entries in feed, 3 new" in out and "Letterboxd 2026-10: 1" in out
    assert cli.main(root + ["collect"]) == 0
    assert "0 new" in capsys.readouterr().out

    assert cli.main(root + ["report", "--month", "2026-11"]) == 0
    stats = json.loads((repo / "data/stats/2026-11.json").read_text(encoding="utf-8"))
    assert stats["music"] is None and stats["films"]["total_films"] == 3 and stats["thin"] is False
    text = (repo / "reports/2026-11/email.md").read_text(encoding="utf-8")
    assert "**3** 部片" in text and "《Beta》(1994)" in text and "听歌" not in text and "稀薄月" not in text

    assert cli.main(root + ["report", "--month", "2026-10"]) == 0
    text = (repo / "reports/2026-10/email.md").read_text(encoding="utf-8")
    assert "稀薄月" in text and "只有 1 部片" in text


def test_cli_collect_keeps_going_when_letterboxd_fails(repo, monkeypatch, capsys):
    def boom(user):
        raise LetterboxdError("down")
    monkeypatch.setattr(cli, "fetch_diary", boom)
    assert cli.main(["--root", str(repo), "collect"]) == 1
    assert "Letterboxd: down" in capsys.readouterr().err


def test_full_report_en():
    films = compute_films([f for f in parse_feed(SAMPLE) if f["watched_date"].startswith("2026-11")], None)
    music = {"total_listens": 0, "distinct_artists": 0, "top_artists": [], "top_tracks": [], "top_artist_share": 0,
             "loop_king": None, "busiest_day": None, "active_days": 0, "time_of_day": {}, "peak_hour": None,
             "new_artists": None, "estimated_minutes": 0}
    text = render_email({"month": "2026-11", "music": music, "films": films, "thin": False}, "en", "default")
    assert "**3** films" in text and "*Alpha* (2020)" in text and "Zero listens" in text
    assert "So why did you finish it?" in text
