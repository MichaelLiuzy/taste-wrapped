"""Month arithmetic in the user's time zone.

Months are cut at local midnight, never at UTC midnight, so a listen at
23:30 on the last night of the month lands in that month.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


@dataclass(frozen=True, order=True)
class Month:
    year: int
    month: int

    @classmethod
    def parse(cls, text: str) -> "Month":
        m = _MONTH.match(text.strip())
        if not m:
            raise ValueError(f"month must look like 2026-11 (got {text!r})")
        return cls(int(m.group(1)), int(m.group(2)))

    @classmethod
    def containing(cls, moment: datetime, tz: ZoneInfo) -> "Month":
        local = moment.astimezone(tz)
        return cls(local.year, local.month)

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"

    def next(self) -> "Month":
        return Month(self.year + 1, 1) if self.month == 12 else Month(self.year, self.month + 1)

    def prev(self) -> "Month":
        return Month(self.year - 1, 12) if self.month == 1 else Month(self.year, self.month - 1)

    def start(self, tz: ZoneInfo) -> datetime:
        """Local midnight on the 1st, as an aware datetime."""
        return datetime(self.year, self.month, 1, tzinfo=tz)

    def bounds_ts(self, tz: ZoneInfo) -> tuple[int, int]:
        """Unix timestamps [start, end) of this month in `tz`."""
        return int(self.start(tz).timestamp()), int(self.next().start(tz).timestamp())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
