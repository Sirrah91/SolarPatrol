"""Event Validation."""
from src.core.logging import get_logger
from src.events.models import EventLogEntry

logger = get_logger("events.validation")


def validate_event_entries(events: list[EventLogEntry]) -> list[str]:
    """Return all validation errors across a list, prefixed with their index."""
    errors = [
        f"Event {i}: {err}"
        for i, e in enumerate(events)
        for err in e.collect_errors()
    ]
    if errors:
        logger.debug(
            "Validation found %d error(s) across %d event(s).",
            len(errors), len(events)
        )
    return errors


def valid_event_mask(events: list[EventLogEntry]) -> list[bool]:
    """Return a boolean validity mask  delegates to event.is_valid."""
    return [e.is_valid for e in events]


def filter_valid_events(events: list[EventLogEntry]) -> list[EventLogEntry]:
    """Return only valid events."""
    return [e for e in events if e.is_valid]
