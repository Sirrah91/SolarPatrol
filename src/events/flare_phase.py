"""Flare Phase Logic."""
from datetime import datetime, timedelta

from src.events.models import EventLogEntry, EventPhase

from src.core.types import SOLIdList
from src.core.logging import get_logger

logger = get_logger("events.flare_phase")


def get_flare_phase(
        image_time: datetime,
        event: EventLogEntry,
        *,
        duration_before_event_sec: float,
        duration_after_event_sec: float,
) -> EventPhase:
    """
    Determine the flare phase for a single timestamp and event.

    This function operates on one (time, event) pair.  For bulk assignment
    across many timestamps use the vectorised
    """
    if not event.is_complete:
        return EventPhase.OTHER

    start = event.start_time
    peak = event.peak_time
    end = event.end_time

    if start - timedelta(seconds=duration_before_event_sec) <= image_time < start:
        return EventPhase.PRECURSOR

    if start <= image_time < peak:
        return EventPhase.IMPULSIVE

    if peak <= image_time < end:
        return EventPhase.DECAY

    if end <= image_time <= end + timedelta(seconds=duration_after_event_sec):
        return EventPhase.POST_DECAY

    return EventPhase.OTHER


def find_sol_ids_for_time(
        image_time: datetime,
        events: list[EventLogEntry],
) -> SOLIdList:
    """
    Return all active SOL IDs for *image_time*.

    O(M) in the number of events  suitable for single-fits_image lookups.
    For bulk lookups across many timestamps use the vectorised version.
    """
    return [
        e.sol_id
        for e in events
        if e.sol_id is not None and e.contains(image_time)
    ]
