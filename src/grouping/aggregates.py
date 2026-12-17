from datetime import datetime

from src.grouping.models import FileTime


def min_file_time(items: list[FileTime]) -> datetime | None:
    """Earliest valid observation time, or ``None`` if no valid entries."""
    return min((ft.time for ft in items if ft.time is not None), default=None)


def max_file_time(items: list[FileTime]) -> datetime | None:
    """Latest valid observation time, or ``None`` if no valid entries."""
    return max((ft.time for ft in items if ft.time is not None), default=None)
