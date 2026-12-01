"""Command-line entry point: `taste-wrapped <command>`.

The GitHub Actions workflows call these commands. Only `check` works in
phase 0; the rest are placeholders filled in by later phases.
"""

from __future__ import annotations

import argparse
import sys

from taste_wrapped import __version__
from taste_wrapped.config import ConfigError, load_config

PLANNED = {
    "collect": "fetch new listens and films into data/ (phase 1-2)",
    "stats": "compute monthly statistics into data/stats/ (phase 1)",
    "report": "write the monthly report and notify via Issue (phase 1-3)",
}


def _check(args: argparse.Namespace) -> int:
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    sources = [name for name, user in (("ListenBrainz", cfg.listenbrainz_user), ("Letterboxd", cfg.letterboxd_user)) if user]
    print(f"config OK: sources={', '.join(sources)}, timezone={cfg.timezone}, "
          f"language={cfg.language}, roast_level={cfg.roast_level}, report at {cfg.report_hour:02d}:00")
    return 0


def _planned(args: argparse.Namespace) -> int:
    print(f"`{args.command}` is not implemented yet: {PLANNED[args.command]}", file=sys.stderr)
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="taste-wrapped", description="A monthly roast of what you listened to and watched.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--config", default="config.yaml", help="path to config.yaml (default: %(default)s)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="validate config.yaml").set_defaults(func=_check)
    for name, text in PLANNED.items():
        sub.add_parser(name, help=text).set_defaults(func=_planned)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
