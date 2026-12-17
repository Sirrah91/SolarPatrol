"""JSON event-log format."""
import json
from pathlib import Path

from src.core.json import json_serial
from src.core.logging import get_logger
from src.events.models import EventLogEntry
from src.events.utils import clean_text, normalize_region
from src.paths.parsing import parse_path
from src.time.parsing import parse_datetime

logger = get_logger("events.formats.json")


def read_json_event_log(filepath: Path | str) -> tuple[list[EventLogEntry], str]:
    """Parse a JSON event log. Returns (entries, "Queried")."""
    filepath = parse_path(filepath)
    with filepath.open("r", encoding="utf-8") as fh:
        raw_records = json.load(fh)

    if not isinstance(raw_records, list):
        raw_records = [raw_records]

    entries = []
    for item in raw_records:
        if not isinstance(item, dict):
            logger.warning("Skipping non-object JSON record in %s: %r", filepath, item)
            continue
        entries.append(
            EventLogEntry(
                start_time=parse_datetime(item.get("start_time")),
                peak_time=parse_datetime(item.get("peak_time")),
                end_time=parse_datetime(item.get("end_time")),
                event_type=clean_text(item.get("event_type")),
                flare_class=clean_text(item.get("flare_class")),
                region_number=normalize_region(item.get("region_number")),
                coordinates=clean_text(item.get("coordinates")),
                sol_id=clean_text(item.get("sol_id")),
            )
        )
    logger.debug(f"JSON log parsed: {len(entries)} events from {filepath}.")
    return entries, "Queried"


def encode_to_json(events: list[EventLogEntry]) -> str:
    return json.dumps([e.to_dict() for e in events], default=json_serial, indent=4)
