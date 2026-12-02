"""Command-line entry point: `taste-wrapped <command>`.

The GitHub Actions workflows call these commands from the root of the
user's repository; all paths (config.yaml, data/, reports/) are relative to
`--root`, which defaults to the current directory.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from taste_wrapped import __version__
from taste_wrapped.config import Config, ConfigError, load_config
from taste_wrapped import tmdb
from taste_wrapped.facts import render_facts
from taste_wrapped.letterboxd import LetterboxdError, fetch_diary
from taste_wrapped.listenbrainz import ListenBrainzError, fetch_range
from taste_wrapped.months import Month, now_utc
from taste_wrapped.report import render_email
from taste_wrapped.slides import write_slides
from taste_wrapped.stats import compute_month
from taste_wrapped.store import films_path, listens_path, merge_jsonl, report_dir, stats_path, write_json

# How long after the 1st a missed monthly report is still sent automatically.
CATCH_UP_DAYS = 3


def _load(args: argparse.Namespace) -> Config | None:
    try:
        return load_config(Path(args.root) / args.config)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return None


def _now(args: argparse.Namespace) -> datetime:
    return datetime.fromisoformat(args.now) if getattr(args, "now", None) else now_utc()


def _check(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if cfg is None:
        return 1
    sources = [name for name, user in (("ListenBrainz", cfg.listenbrainz_user), ("Letterboxd", cfg.letterboxd_user)) if user]
    print(f"config OK: sources={', '.join(sources)}, timezone={cfg.timezone}, "
          f"language={cfg.language}, tone={cfg.tone}, report at {cfg.report_hour:02d}:00")
    return 0


def _collect(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if cfg is None:
        return 1
    root = Path(args.root)
    if args.month:
        months = sorted({Month.parse(m) for m in args.month})
    else:
        # This month plus last month: Spotify syncs to ListenBrainz late at times.
        current = Month.containing(_now(args), cfg.tz)
        months = [current.prev(), current]

    failed = False
    if cfg.listenbrainz_user:
        for month in months:
            start, end = month.bounds_ts(cfg.tz)
            try:
                listens = fetch_range(cfg.listenbrainz_user, start, end)
            except ListenBrainzError as exc:
                print(f"ListenBrainz {month}: {exc}", file=sys.stderr)
                failed = True
                break
            added = merge_jsonl(listens_path(root, month), listens)
            print(f"ListenBrainz {month}: {len(listens)} listens fetched, {added} new")

    if cfg.letterboxd_user:
        # The feed only holds the latest ~50 entries, so keep every month it
        # covers, not just the ones asked for. Diary dates are already local.
        try:
            diary = fetch_diary(cfg.letterboxd_user)
        except LetterboxdError as exc:
            print(f"Letterboxd: {exc}", file=sys.stderr)
            diary, failed = [], True
        by_month: dict[str, list] = defaultdict(list)
        for film in diary:
            by_month[film["watched_date"][:7]].append(film)
        for month_key in sorted(by_month):
            added = merge_jsonl(films_path(root, Month.parse(month_key)), by_month[month_key], sort_key="watched_date")
            print(f"Letterboxd {month_key}: {len(by_month[month_key])} diary entries in feed, {added} new")
        if not diary and not failed:
            print("Letterboxd: feed has no diary entries")

        key = os.environ.get("TMDB_API_KEY", "").strip()
        if key:
            try:
                n = tmdb.enrich(root, [f["tmdb_id"] for f in diary if f.get("tmdb_id")], key, cfg.language)
                print(f"TMDB: {n} films looked up")
            except PermissionError as exc:
                print(f"TMDB: {exc}; film details skipped", file=sys.stderr)
    return 1 if failed else 0


def _month_stats(root: Path, month: Month, cfg: Config) -> dict:
    return compute_month(
        root, month, cfg.tz,
        music=bool(cfg.listenbrainz_user),
        films=bool(cfg.letterboxd_user),
        tmdb_cache=tmdb.load_cache(root) or None,
    )


def _target_month(args: argparse.Namespace, cfg: Config) -> Month:
    if args.month:
        return Month.parse(args.month)
    return Month.containing(_now(args), cfg.tz).prev()


def _stats(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if cfg is None:
        return 1
    root, month = Path(args.root), _target_month(args, cfg)
    stats = _month_stats(root, month, cfg)
    write_json(stats_path(root, month), stats)
    print(stats_path(root, month))
    return 0


def _report(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if cfg is None:
        return 1
    root, month = Path(args.root), _target_month(args, cfg)
    stats = _month_stats(root, month, cfg)
    write_json(stats_path(root, month), stats)
    folder = report_dir(root, month)
    folder.mkdir(parents=True, exist_ok=True)
    # facts.md is what the user's Claude reads to write the roast; email.md is
    # the template report kept as a fallback.
    (folder / "facts.md").write_text(render_facts(stats, cfg.language), encoding="utf-8")
    (folder / "email.md").write_text(render_email(stats, cfg.language, cfg.tone), encoding="utf-8")
    write_slides(root, str(month), cfg.language)  # data only until roast.md exists
    print(folder)
    return 0


def _slides(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if cfg is None:
        return 1
    root = Path(args.root)
    if args.all:
        stats_dir = root / "data" / "stats"
        months = sorted(p.stem for p in stats_dir.glob("*.json")) if stats_dir.is_dir() else []
    else:
        months = [str(_target_month(args, cfg))]
    written = 0
    for month in months:
        out = write_slides(root, month, cfg.language)
        if out is None:
            print(f"{month}: no stats yet (run `taste-wrapped report --month {month}` first)", file=sys.stderr)
            continue
        print(out)
        written += 1
    return 0 if written or args.all else 1


def _due(args: argparse.Namespace) -> int:
    """Print last month (YYYY-MM) if its report should go out now, else print nothing.

    report.yml runs hourly around the turn of the month; this decides, in the
    user's own time zone, whether the moment has come. A month already on
    file is never computed twice by the schedule, and a run delayed by GitHub
    still happens within CATCH_UP_DAYS.
    """
    cfg = _load(args)
    if cfg is None:
        return 1
    local = _now(args).astimezone(cfg.tz)
    this_month = Month.containing(local, cfg.tz)
    target = this_month.prev()
    if args.force:
        print(target)
        return 0
    send_at = this_month.start(cfg.tz) + timedelta(hours=cfg.report_hour)
    already = (report_dir(Path(args.root), target) / "facts.md").exists()
    if send_at <= local < this_month.start(cfg.tz) + timedelta(days=CATCH_UP_DAYS) and not already:
        print(target)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="taste-wrapped", description="A monthly roast of what you listened to and watched.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--root", default=".", help="repository root holding config.yaml, data/ and reports/ (default: %(default)s)")
    parser.add_argument("--config", default="config.yaml", help="config file, relative to --root (default: %(default)s)")
    parser.add_argument("--now", help=argparse.SUPPRESS)  # ISO timestamp, for tests
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="validate config.yaml").set_defaults(func=_check)

    p = sub.add_parser("collect", help="fetch new listens and films into data/ (listens: this month and last month by default)")
    p.add_argument("--month", action="append", help="YYYY-MM of listens to fetch; repeatable (Letterboxd always reads its whole feed)")
    p.set_defaults(func=_collect)

    for name, func, text in (
        ("stats", _stats, "compute data/stats/YYYY-MM.json"),
        ("report", _report, "write data/stats/YYYY-MM.json, reports/YYYY-MM/facts.md, email.md and slides.html"),
    ):
        p = sub.add_parser(name, help=f"{text} (default: last month)")
        p.add_argument("--month", help="YYYY-MM (default: last month in your time zone)")
        p.set_defaults(func=func)

    p = sub.add_parser("slides", help="write reports/YYYY-MM/slides.html, one self-contained swipeable page (default: last month)")
    p.add_argument("--month", help="YYYY-MM (default: last month in your time zone)")
    p.add_argument("--all", action="store_true", help="every month that has stats")
    p.set_defaults(func=_slides)

    p = sub.add_parser("due", help="print last month if its report is due now")
    p.add_argument("--force", action="store_true", help="print last month even if not due (manual runs)")
    p.set_defaults(func=_due)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
