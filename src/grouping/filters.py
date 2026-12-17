"""Collection-level filtering, sorting, and extraction for grouping models."""
from datetime import datetime

import numpy as np

from src.core.numeric import nan_if_none
from src.core.logging import get_logger
from src.grouping.models import FileTime, FlareGroup

logger = get_logger("grouping.filters")


# ---------------------------------------------------------------------------
# FileTime
# ---------------------------------------------------------------------------

def filter_valid_file_times(items: list[FileTime]) -> list[FileTime]:
    """Return only entries where ``time`` is present."""
    filtered = [ft for ft in items if ft.is_valid]
    logger.debug(f"Filtered FileTime entries: {len(filtered)} / {len(items)} valid.")
    return filtered


def filter_file_times_by_time(
        items: list[FileTime],
        from_time: datetime | None,
        to_time: datetime | None,
) -> list[FileTime]:
    """
    Keep only entries whose time falls within ``[from_time, to_time]``.

    Entries with ``time=None`` are always dropped.  Either bound may be
    ``None`` meaning "open".
    """
    return [
        ft for ft in items
        if ft.is_valid
        and (from_time is None or ft.time >= from_time)
        and (to_time is None or ft.time <= to_time)
    ]


def file_time_paths(items: list[FileTime]) -> list:
    """Extract a flat list of Paths from a list of FileTime instances."""
    return [ft.path for ft in items]


def file_time_times(items: list[FileTime]) -> list[datetime | None]:
    """Extract a flat list of datetimes from a list of FileTime instances."""
    return [ft.time for ft in items]


# ---------------------------------------------------------------------------
# FlareGroup
# ---------------------------------------------------------------------------

def filter_valid_groups(groups: list[FlareGroup]) -> list[FlareGroup]:
    """Filter out groups that have a NaN or missing cadence."""
    filtered = [g for g in groups if not np.isnan(nan_if_none(g.cadence))]
    logger.debug(f"Filtered FlareGroup entries: {len(filtered)} / {len(groups)} valid.")
    return filtered
