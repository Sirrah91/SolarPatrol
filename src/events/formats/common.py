"""Shared parsing helpers used across multiple event-log formats."""
import re
from datetime import datetime
from typing import Iterable

from src.time.parsing import parse_datetime
from src.events.utils import clean_text
from src.core.logging import get_logger

logger = get_logger("events.format.common")


def parse_time_against_date(value, base_date: str | None) -> datetime | None:
    """Parse an 'HH:MM:SS' or 'HHMM' fragment against a 'YYYY/MM/DD' base date string."""
    text = clean_text(value)
    if text is None or base_date is None:
        return None
    return parse_datetime(f"{base_date} {text}")


def detect_creator(lines: Iterable[str]) -> str:
    creator = "Solar Patrol"
    for line in lines:
        if line.startswith(":") and "Created" in line:
            if "patrola" not in line.lower():
                creator = "Queried"
            break
    return creator


def extract_date_prefix(lines: Iterable[str]) -> datetime | None:
    for line in lines:
        if line.startswith(":") and "Date" in line:
            m = re.search(r":Date:\s*(\d{4})\s+(\d{2})\s+(\d{2})", line)
            if m:
                y, mo, d = map(int, m.groups())
                return datetime(y, mo, d)
    return None


def find_header_line(lines: Iterable[str]) -> str | None:
    return next(
        (ln for ln in lines if ln.startswith("#") and "Event" in ln and "Begin" in ln),
        None,
    )


def pad_field(value: str, width: int, *, label: str = "label") -> str:
    """Left-justify *value* to *width*, logging if it's likely to overflow into the next column.
    """
    if len(value) > width - 2:
        logger.debug(
            "Field %r=%r (%d chars) may overflow column width %d.",
            label,
            value,
            len(value),
            width
        )
    return f"{value:<{width}}"
