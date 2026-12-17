"""Filename-based time extraction."""
import re
from datetime import datetime
from pathlib import Path

from src.paths.parsing import parse_path
from src.time.parsing import parse_datetime


TIME_PATTERNS = (
    re.compile(r"(\d{4}-\d{2}-\d{2}_\d{2}_\d{2}_\d{2})"),
    re.compile(r"(\d{8}_\d{6}(?:\.\d+)?)"),
)


def time_from_filename(
        filename: Path | str,
) -> datetime | None:
    """
    Extract observation time from filename.
    """
    basename = parse_path(filename).name

    for pattern in TIME_PATTERNS:
        match = pattern.search(basename)

        if match:
            return parse_datetime(match.group(1))

    return None
