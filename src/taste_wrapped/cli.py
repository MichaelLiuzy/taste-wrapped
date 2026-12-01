"""Command-line entry point: `taste-wrapped <command>`.

The GitHub Actions workflows call these commands from the root of the
user's repository; all paths (config.yaml, data/, reports/) are relative to
`--root`, which defaults to the current directory.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

from taste_wrapped import __version__
from taste_wrapped.config import Config, ConfigError, load_config
from taste_wrapped.listenbrainz import ListenBrainzError, fetch_range
from taste_wrapped.months import Month, now_utc
from taste_wrapped.report import render_email
from taste_wrapped.stats import compute_month
from taste_wrapped.store import listens_path, merge_jsonl, report_dir, stats_path, write_json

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
          f"language={cfg.language}, roast_level={cfg.roast_level}, report at {cfg.report_hour:02d}:00")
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

    if not cfg.listenbrainz_user:
        print("ListenBrainz: no username in config.yaml, skipping")
    else:
        for month in months:
            start, end = month.bounds_ts(cfg.tz)
            try:
                listens = fetch_range(cfg.listenbrainz_user, start, end)
            except ListenBrainzError as exc:
                print(f"ListenBrainz {month}: {exc}", file=sys.stderr)
                return 1
            added = merge_jsonl(listens_path(root, month), listens)
            print(f"ListenBrainz {month}: {len(listens)} listens fetched, {added} new")
    if cfg.letterboxd_user:
        print("Letterboxd: not collected yet (arrives in phase 2)")
    return 0


def _target_month(args: argparse.Namespace, cfg: Config) -> Month:
    if args.month:
        return Month.parse(args.month)
    return Month.containing(_now(args), cfg.tz).prev()


def _stats(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if cfg is None:
        return 1
    root, month = Path(args.root), _target_month(args, cfg)
    stats = compute_month(root, month, cfg.tz)
    write_json(stats_path(root, month), stats)
    print(f"{stats_path(root, month)}: {stats['total_listens']} listens")
    return 0


def _report(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if cfg is None:
        return 1
    root, month = Path(args.root), _target_month(args, cfg)
    stats = compute_month(root, month, cfg.tz)
    write_json(stats_path(root, month), stats)
    out = report_dir(root, month) / "email.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_email(stats, cfg.language, cfg.roast_level), encoding="utf-8")
    print(out)
    return 0


def _due(args: argparse.Namespace) -> int:
    """Print last month (YYYY-MM) if its report should go out now, else print nothing.

    report.yml runs hourly around the turn of the month; this decides, in the
    user's own time zone, whether the moment has come. A report already on
    file is never sent twice, and a run delayed by GitHub still goes out
    within CATCH_UP_DAYS.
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
    if not cfg.listenbrainz_user:
        return 0
    send_at = this_month.start(cfg.tz) + timedelta(hours=cfg.report_hour)
    already = (report_dir(Path(args.root), target) / "email.md").exists()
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

    p = sub.add_parser("collect", help="fetch new listens into data/listens/ (default: this month and last month)")
    p.add_argument("--month", action="append", help="YYYY-MM to fetch; repeatable")
    p.set_defaults(func=_collect)

    for name, func, text in (
        ("stats", _stats, "compute data/stats/YYYY-MM.json"),
        ("report", _report, "write data/stats/YYYY-MM.json and reports/YYYY-MM/email.md"),
    ):
        p = sub.add_parser(name, help=f"{text} (default: last month)")
        p.add_argument("--month", help="YYYY-MM (default: last month in your time zone)")
        p.set_defaults(func=func)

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
