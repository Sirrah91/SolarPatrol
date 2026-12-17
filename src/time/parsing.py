"""Datetime parsing utilities."""

from datetime import datetime, timezone
import re
from typing import Literal

from astropy.time import Time
from pandas import NaT, Timestamp


_TIME_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d_%H_%M_%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y.%m.%d_%H:%M:%S",
    "%Y%m%d_%H%M%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%dT%H",
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y/%m/%d %H:%M:%S.%f",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y/%m/%d %H",
    "%Y/%m/%d",
    "%d/%m/%Y %H:%M:%S.%f",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H",
    "%d/%m/%Y",
    "%d.%m.%Y",
)

_SCALE_RE = re.compile(r"_(TAI|UTC|TT)$", re.IGNORECASE)


def parse_datetime(
        date_object: datetime | Timestamp | Time | str | None,
) -> datetime | None:
    """
    Parse a datetime value and return a timezone-aware UTC datetime.

    Naive datetime objects and strings without a timezone are assumed to
    represent UTC. Strings explicitly marked TAI or TT are converted to UTC
    using Astropy.
    """
    if date_object is None or date_object is NaT:
        return None

    if isinstance(date_object, Timestamp):
        return _as_utc(date_object.to_pydatetime())

    if isinstance(date_object, Time):
        return date_object.utc.to_datetime(timezone=timezone.utc)

    if isinstance(date_object, datetime):
        return _as_utc(date_object)

    if not isinstance(date_object, str):
        return None

    text = date_object.strip()
    if not text:
        return None

    scale_match = _SCALE_RE.search(text)
    if scale_match:
        scale = scale_match.group(1).lower()
        raw_datetime = _parse_datetime_text(text[:scale_match.start()])
        if raw_datetime is None:
            return None

        return Time(raw_datetime, scale=scale).utc.to_datetime(
            timezone=timezone.utc
        )

    parsed = _parse_datetime_text(text)
    return _as_utc(parsed) if parsed is not None else None


def parse_time_to_astropy(
        time_str: str,
        default_scale: Literal["utc", "tai", "tt"] = "utc",
) -> Time:
    """
    Parse a FITS/JSOC time string into an Astropy Time object.

    A trailing ``_TAI``, ``_UTC``, or ``_TT`` overrides *default_scale*.
    """
    text = time_str.strip()
    scale: Literal["utc", "tai", "tt"] = default_scale

    scale_match = _SCALE_RE.search(text)
    if scale_match:
        scale = scale_match.group(1).lower()  # type: ignore[assignment]
        text = text[:scale_match.start()]

    parsed = _parse_datetime_text(text)
    if parsed is None:
        raise ValueError(f"Unparseable time string: {time_str}")

    return Time(parsed, scale=scale)


def _as_utc(value: datetime) -> datetime:
    """Treat naive values as UTC and convert aware values to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _parse_datetime_text(text: str) -> datetime | None:
    """Parse datetime text without assigning or changing its timezone."""
    text = _normalise_fractional_seconds(text.strip())
    if not text:
        return None

    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass

    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass

    return None


def _normalise_fractional_seconds(text: str) -> str:
    """Reduce sub-second precision to Python datetime's microsecond limit."""
    return re.sub(r"(\.\d{6})\d+", r"\1", text.strip())
