"""Monthly JSONL files under data/: one record per line, oldest first."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from taste_wrapped.months import Month


def listens_path(root: Path, month: Month) -> Path:
    return root / "data" / "listens" / f"{month}.jsonl"


def films_path(root: Path, month: Month) -> Path:
    return root / "data" / "films" / f"{month}.jsonl"


def stats_path(root: Path, month: Month) -> Path:
    return root / "data" / "stats" / f"{month}.json"


def report_dir(root: Path, month: Month) -> Path:
    return root / "reports" / str(month)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def merge_jsonl(path: Path, items: Iterable[dict[str, Any]], key: str = "id", sort_key: str = "listened_at") -> int:
    """Add records whose `key` is not in the file yet. Returns how many were added.

    The file is rewritten only when something was added, so a repeat run
    leaves it untouched and the workflow has nothing to commit.
    """
    existing = read_jsonl(path)
    seen = {rec[key] for rec in existing}
    added = [it for it in items if it[key] not in seen and not seen.add(it[key])]
    if not added:
        return 0
    merged = sorted(existing + added, key=lambda r: (r[sort_key], r[key]))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for rec in merged:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    tmp.replace(path)
    return len(added)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def earlier_listen_months(root: Path, month: Month) -> list[Month]:
    folder = root / "data" / "listens"
    out = []
    for p in folder.glob("*.jsonl") if folder.is_dir() else []:
        try:
            m = Month.parse(p.stem)
        except ValueError:
            continue
        if m < month:
            out.append(m)
    return sorted(out)
