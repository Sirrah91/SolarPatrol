from src.grouping.models import FileTime


def sort_file_times(items: list[FileTime]) -> list[FileTime]:
    """Sort by observation time, placing ``None`` times last."""
    return sorted(items, key=lambda ft: (ft.time is None, ft.time))
