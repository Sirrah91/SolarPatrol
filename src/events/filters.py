"""Event Filtering."""
from datetime import datetime

from src.events.models import EventLogEntry
from src.core.logging import get_logger

logger = get_logger("events.filters")


def filter_events_by_time(
        events: list[EventLogEntry],
        from_time: datetime,
        to_time: datetime,
) -> list[EventLogEntry]:
    """Keep only events that overlap ``[from_time, to_time]``."""
    filtered = [e for e in events if e.overlaps(from_time, to_time)]
    logger.debug("Filtered events: %d / %d remain.", len(filtered), len(events))
    return filtered
