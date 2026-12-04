import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from taste_wrapped import cli, listenbrainz
from taste_wrapped.listenbrainz import ListenBrainzError, fetch_range, normalize
from taste_wrapped.months import Month
from taste_wrapped.report import render_email
from taste_wrapped.stats import compute_music as compute
from taste_wrapped.store import merge_jsonl, read_jsonl

SH = ZoneInfo("Asia/Shanghai")


def raw(ts, artist="A", track="T", msid=None, duration_ms=200_000):
    return {
        "listened_at": ts,
        "recording_msid": msid or f"msid-{artist}-{track}",
        "track_metadata": {
            "artist_name": artist,
            "track_name": track,
            "release_name": "R",
            "additional_info": {"duration_ms": duration_ms},
            "mbid_mapping": {"recording_mbid": "rec", "artist_mbids": ["art"]},
        },
    }


class FakeAPI:
    """Serves a fixed list of listens the way ListenBrainz does: newest first, listened_at < max_ts."""

    def __init__(self, listens, status=None):
        self.listens = sorted(listens, key=lambda r: -r["listened_at"])
        self.status = list(status or [])
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if self.status:
            code = self.status.pop(0)
            return code, {"X-RateLimit-Reset-In": "0"}, b"{}"
        q = dict(p.split("=") for p in url.split("?")[1].split("&"))
        max_ts, count = int(q["max_ts"]), int(q["count"])
        page = [r for r in self.listens if r["listened_at"] < max_ts][:count]
        return 200, {}, json.dumps({"payload": {"count": len(page), "listens": page}}).encode()


# --- months -------------------------------------------------------------

def test_month_bounds_follow_local_time():
    start, end = Month(2026, 11).bounds_ts(SH)
    assert datetime.fromtimestamp(start, timezone.utc) == datetime(2026, 10, 31, 16, tzinfo=timezone.utc)
    assert datetime.fromtimestamp(end, timezone.utc) == datetime(2026, 11, 30, 16, tzinfo=timezone.utc)
    assert Month(2026, 1).prev() == Month(2025, 12) and Month(2026, 12).next() == Month(2027, 1)
    with pytest.raises(ValueError):
        Month.parse("2026-13")


# --- ListenBrainz -------------------------------------------------------

def test_fetch_walks_back_across_pages_and_stops_at_month_start():
    start, end = 1000, 2000
    listens = [raw(ts, track=f"t{ts}") for ts in range(900, 2100, 10)]
    api = FakeAPI(listens)
    got = fetch_range("alice", start, end, http_get=api, sleep=lambda s: None, page_size=7)
    assert [r["listened_at"] for r in got] == list(range(1000, 2000, 10))
    assert len({r["id"] for r in got}) == len(got)
    assert api.urls[0].endswith("max_ts=2000&count=7")


def test_fetch_keeps_listens_sharing_a_second_across_page_boundary():
    listens = [raw(1500, track=f"same{i}") for i in range(3)] + [raw(1400), raw(1600)]
    got = fetch_range("alice", 1000, 2000, http_get=FakeAPI(listens), sleep=lambda s: None, page_size=3)
    assert len(got) == 5


def test_fetch_retries_rate_limit_and_reports_unknown_user():
    api = FakeAPI([raw(1500)], status=[429, 503])
    assert len(fetch_range("a", 1000, 2000, http_get=api, sleep=lambda s: None)) == 1
    with pytest.raises(ListenBrainzError, match="not found"):
        fetch_range("a", 1000, 2000, http_get=FakeAPI([], status=[404]), sleep=lambda s: None)


def test_normalize_without_msid_or_duration():
    r = raw(1500)
    r["recording_msid"] = None
    r["track_metadata"]["additional_info"] = {"duration": 180}
    item = normalize(r)
    assert item["id"].startswith("1500-") and item["duration_ms"] == 180_000


# --- store --------------------------------------------------------------

def test_merge_is_idempotent(tmp_path):
    path = tmp_path / "data" / "listens" / "2026-11.jsonl"
    items = [normalize(raw(ts)) for ts in (3, 1, 2)]
    assert merge_jsonl(path, items) == 3
    before = path.read_bytes()
    assert merge_jsonl(path, items) == 0
    assert path.read_bytes() == before
    assert merge_jsonl(path, items + [normalize(raw(4))]) == 1
    assert [r["listened_at"] for r in read_jsonl(path)] == [1, 2, 3, 4]


# --- stats & report -----------------------------------------------------

def _local_ts(y, m, d, h):
    return int(datetime(y, m, d, h, tzinfo=SH).timestamp())


def _month_listens():
    out = []
    for i in range(4):  # loop king: 4 plays of "Hit" on Nov 3 at 01:00-ish
        out.append(normalize(raw(_local_ts(2026, 11, 3, 1) + i, artist="Star", track="Hit")))
    out.append(normalize(raw(_local_ts(2026, 11, 5, 20), artist="Star", track="Other", duration_ms=None)))
    out.append(normalize(raw(_local_ts(2026, 11, 30, 23), artist="Newbie", track="Fresh")))
    return out


def test_stats_numbers():
    s = compute(_month_listens(), SH, Month(2026, 11), earlier_artists={"Star"})
    assert s["total_listens"] == 6
    assert s["top_artists"][0] == {"name": "Star", "plays": 5}
    assert s["top_tracks"][0] == {"track": "Hit", "artist": "Star", "plays": 4}
    assert s["artist_list"] == [{"name": "Star", "plays": 5}, {"name": "Newbie", "plays": 1}]
    assert s["track_list"][0] == s["top_tracks"][0] and len(s["track_list"]) == s["distinct_tracks"]
    assert s["loop_king"] == {"track": "Hit", "artist": "Star", "date": "2026-11-03", "plays": 4}
    assert s["hours"][1] == 4 and s["hours"][23] == 1 and s["peak_hour"] == 1
    assert s["time_of_day"]["late_night"] == 4
    assert s["new_artists"] == {"count": 1, "top": [{"name": "Newbie", "plays": 1}]}
    # 5 known x 200 s + 1 unknown x 210 s = 1210 s
    assert s["estimated_minutes"] == round(1210 / 60)
    assert compute(_month_listens(), SH, Month(2026, 11), None)["new_artists"] is None


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_report_quotes_only_stats_numbers(lang):
    s = {"month": "2026-11", "music": compute(_month_listens(), SH, Month(2026, 11), earlier_artists={"Star"}),
         "films": None, "thin": False}
    text = render_email(s, lang, "default")
    assert "Hit" in text and "Star" in text and "2026-11-03" in text
    assert "67%" in text  # 4 of 6 plays after midnight
    empty = render_email({"month": "2026-11", "music": compute([], SH, Month(2026, 11), None), "films": None, "thin": True},
                         lang, "sharp")
    assert "ListenBrainz" in empty


# --- CLI ----------------------------------------------------------------

@pytest.fixture
def repo(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "listenbrainz:\n  username: alice\ntimezone: Asia/Shanghai\nreport:\n  hour: 9\n", encoding="utf-8")
    return tmp_path


def test_cli_collect_then_report(repo, monkeypatch, capsys):
    listens = [raw(_local_ts(2026, 11, d, 12), track=f"t{d}") for d in range(1, 31)]
    listens.append(raw(_local_ts(2026, 12, 1, 0)))  # belongs to December, local time
    api = FakeAPI(listens)
    monkeypatch.setattr(listenbrainz, "_urllib_get", api)
    monkeypatch.setattr(cli, "fetch_range", lambda u, s, e: fetch_range(u, s, e, http_get=api, sleep=lambda x: None))

    root = ["--root", str(repo)]
    assert cli.main(root + ["collect", "--month", "2026-11"]) == 0
    assert "30 listens fetched, 30 new" in capsys.readouterr().out
    assert cli.main(root + ["collect", "--month", "2026-11"]) == 0
    assert "0 new" in capsys.readouterr().out

    assert cli.main(root + ["--now", "2026-12-01T02:00:00+00:00", "report"]) == 0
    stats = json.loads((repo / "data/stats/2026-11.json").read_text(encoding="utf-8"))
    assert stats["music"]["total_listens"] == 30 and stats["films"] is None and not stats["thin"]
    assert "30" in (repo / "reports/2026-11/email.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("now, expected", [
    ("2026-11-30T23:00:00+00:00", ""),         # 07:00 Dec 1 in Shanghai: too early
    ("2026-12-01T01:30:00+00:00", "2026-11"),  # 09:30 Dec 1 in Shanghai: due
    ("2026-12-02T10:00:00+00:00", "2026-11"),  # GitHub ran late: still sent
    ("2026-12-05T10:00:00+00:00", ""),         # past the catch-up window
])
def test_cli_due(repo, capsys, now, expected):
    assert cli.main(["--root", str(repo), "--now", now, "due"]) == 0
    assert capsys.readouterr().out.strip() == expected


def test_cli_due_not_twice_and_force(repo, capsys):
    (repo / "reports/2026-11").mkdir(parents=True)
    (repo / "reports/2026-11/facts.md").write_text("done", encoding="utf-8")
    cli.main(["--root", str(repo), "--now", "2026-12-01T02:00:00+00:00", "due"])
    assert capsys.readouterr().out.strip() == ""
    cli.main(["--root", str(repo), "--now", "2026-12-01T02:00:00+00:00", "due", "--force"])
    assert capsys.readouterr().out.strip() == "2026-11"


def test_cli_bad_month(repo, capsys):
    assert cli.main(["--root", str(repo), "report", "--month", "Nov"]) == 2
