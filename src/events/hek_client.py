"""HEK Client."""
from datetime import datetime
from dataclasses import replace
from pathlib import Path

from sunpy.net import Fido, attrs as a

from src.core.logging import get_logger
from src.core.types import EventType
from src.events.coordinates import tuple_coordinate_to_str
from src.events.models import EventLogEntry, HEKLoadResult
from src.events.formats.dispatch import read_event_log
from src.events.utils import clean_text
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path
from src.time.parsing import parse_datetime

logger = get_logger("events.hek_client")

_OBSERVATORY_MAP: dict[str, str] = {
    "FL": "GOES",
    "CE": "LASCO",
    "SS": "SDO", "AR": "SDO", "FI": "SDO", "FE": "SDO", "FA": "SDO",
    "CJ": "SDO", "ER": "SDO",
    "EE": "IRIS", "BU": "IRIS",
}


def query_hek_events(
        from_time: datetime,
        to_time: datetime,
        *,
        event_type: EventType = "FL",
        min_goes_class: str | None,
) -> list[EventLogEntry]:
    """
    Query HEK and return typed event records.
    """
    observatory = _OBSERVATORY_MAP.get(event_type)
    if observatory is None:
        raise ValueError(f"Unsupported event type: {event_type!r}")

    query_args = [a.Time(from_time, to_time), a.hek.EventType(event_type), a.hek.OBS.Observatory == observatory]

    if event_type == "FL" and min_goes_class:
        query_args.append(a.hek.FL.GOESCls >= min_goes_class)

    logger.debug("Querying HEK: %s from %s to %s.", event_type, from_time, to_time)

    try:
        result = Fido.search(*query_args)
        table = result["hek"]

    except Exception as exc:
        logger.error("HEK query failed: %s", exc)
        return []

    if not table:
        logger.warning("No events found for %s.", event_type)
        return []

    events = [
        EventLogEntry(
            start_time=parse_datetime(row["event_starttime"]),
            peak_time=parse_datetime(row["event_peaktime"]),
            end_time=parse_datetime(row["event_endtime"]),
            flare_class=clean_text(row.get("fl_goescls", None)),
            event_type=clean_text(row.get("event_type", None)),
            region_number=clean_text(row.get("ar_noaanum", None)),
            coordinates=_parse_hek_coord(row.get("event_coord", None)),
            sol_id=clean_text(row.get("SOL_standard", None)),
        )
        for row in table
    ]

    logger.debug("Found %d %s event(s).", len(events), event_type)
    return events


def load_events_from_file(path: Path | str) -> HEKLoadResult:
    path = parse_path(path)

    if not is_file(path):
        raise FileNotFoundError(path)

    events, creator = read_event_log(path)
    return HEKLoadResult(
        events=events,
        provider=creator,
    )


def load_events_from_hek(
        *,
        from_time: datetime,
        to_time: datetime,
        event_types: tuple[EventType, ...],
        min_flare_class: str | None,
) -> HEKLoadResult:
    """Query HEK for multiple event types and return combined results."""
    events: list[EventLogEntry] = []

    for event_type in event_types:
        events.extend(
            query_hek_events(
                from_time=from_time,
                to_time=to_time,
                event_type=event_type,
                min_goes_class=min_flare_class,
            )
        )

    return HEKLoadResult(
        events=events,
        provider="Queried",
    )


def get_events(
        event_file: Path | str | None,
        *,
        from_time: datetime | None,
        to_time: datetime | None,
        event_types: tuple[EventType, ...],
        min_flare_class: str | None = None,
        use_for_timing: bool = True,
) -> HEKLoadResult:
    """Load events from a file or query HEK, returning a :class:`HEKLoadResult`."""
    event_file = parse_path(event_file)

    try:
        if event_file is not None:
            result = load_events_from_file(event_file)
        else:
            if from_time is None or to_time is None:
                raise ValueError(
                    "from_time and to_time are required when no event file is supplied."
                )

            result = load_events_from_hek(
                from_time=from_time,
                to_time=to_time,
                event_types=event_types,
                min_flare_class=min_flare_class,
            )

    except Exception:

        if use_for_timing:
            raise

        logger.exception("Unable to obtain HEK events.")

        return HEKLoadResult(
            events=[],
            provider="unknown",
            used_for_timing=False,
            failed=True,
        )

    return replace(result, used_for_timing=use_for_timing)


def _parse_hek_coord(coord: object) -> str | None:
    if hasattr(coord, "lat") and hasattr(coord, "lon"):
        try:
            return tuple_coordinate_to_str((coord.lon.value, coord.lat.value))
        except Exception:
            pass
    return clean_text(coord)
