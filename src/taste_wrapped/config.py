"""Load and validate config.yaml.

All problems are collected and reported together, so the setup check can
tell the user everything that is wrong in one Issue comment.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

LANGUAGES = ("zh", "en")
TONES = ("mild", "default", "sharp")
# Earlier names, still accepted: `roast_level: gentle|default|savage`.
LEGACY_TONES = {"gentle": "mild", "savage": "sharp"}
VISIBILITIES = ("public", "private")


class ConfigError(Exception):
    """Raised when config.yaml is missing or invalid. `problems` lists every issue found."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("config.yaml has problems:\n" + "\n".join(f"- {p}" for p in problems))


@dataclass(frozen=True)
class Config:
    listenbrainz_user: str | None
    letterboxd_user: str | None
    timezone: str
    language: str
    tone: str
    visibility: str
    report_hour: int
    slides_url: str | None = None

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def _section(raw: dict[str, Any], key: str, problems: list[str]) -> dict[str, Any]:
    value = raw.get(key) or {}
    if not isinstance(value, dict):
        problems.append(f"`{key}` must be a section with keys under it")
        return {}
    return value


def _username(section: dict[str, Any], name: str, problems: list[str]) -> str | None:
    value = section.get("username")
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not value.strip() or any(c.isspace() for c in value.strip()):
        problems.append(f"`{name}.username` must be a single word without spaces")
        return None
    return value.strip()


def _choice(raw: dict[str, Any], key: str, allowed: tuple[str, ...], default: str, problems: list[str]) -> str:
    value = raw.get(key, default)
    if value not in allowed:
        problems.append(f"`{key}` must be one of {', '.join(allowed)} (got {value!r})")
        return default
    return value


def parse_config(raw: Any) -> Config:
    """Validate an already-parsed YAML document and return a Config."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError(["config.yaml must be a mapping of keys to values"])

    problems: list[str] = []

    lb_user = _username(_section(raw, "listenbrainz", problems), "listenbrainz", problems)
    lbxd_user = _username(_section(raw, "letterboxd", problems), "letterboxd", problems)
    if lb_user is None and lbxd_user is None and not problems:
        problems.append("set at least one of `listenbrainz.username` or `letterboxd.username`")

    timezone = raw.get("timezone")
    if not isinstance(timezone, str) or not timezone:
        problems.append("`timezone` is required, e.g. Asia/Shanghai or America/New_York")
        timezone = "UTC"
    else:
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            problems.append(f"`timezone` {timezone!r} is not a known IANA time zone, e.g. Asia/Shanghai")
            timezone = "UTC"

    language = _choice(raw, "language", LANGUAGES, "zh", problems)
    if "tone" not in raw and "roast_level" in raw:
        tone_raw = {"tone": LEGACY_TONES.get(raw["roast_level"], raw["roast_level"])}
    else:
        tone_raw = raw
    tone = _choice(tone_raw, "tone", TONES, "default", problems)
    visibility = _choice(raw, "visibility", VISIBILITIES, "public", problems)

    report = _section(raw, "report", problems)
    report_hour = report.get("hour", 9)
    if isinstance(report_hour, bool) or not isinstance(report_hour, int) or not 0 <= report_hour <= 23:
        problems.append(f"`report.hour` must be a whole number from 0 to 23 (got {report_hour!r})")
        report_hour = 9

    slides = _section(raw, "slides", problems)
    slides_url = slides.get("url") or None
    if slides_url is not None and (not isinstance(slides_url, str) or not slides_url.startswith("https://")):
        problems.append(f"`slides.url` must start with https:// (got {slides_url!r})")
        slides_url = None

    if problems:
        raise ConfigError(problems)

    return Config(
        listenbrainz_user=lb_user,
        letterboxd_user=lbxd_user,
        timezone=timezone,
        language=language,
        tone=tone,
        visibility=visibility,
        report_hour=report_hour,
        slides_url=slides_url.rstrip("/") + "/" if slides_url else None,
    )


def load_config(path: str | Path = "config.yaml") -> Config:
    path = Path(path)
    if not path.is_file():
        raise ConfigError([f"{path} not found"])
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError([f"{path} is not valid YAML: {exc}"]) from exc
    return parse_config(raw)
