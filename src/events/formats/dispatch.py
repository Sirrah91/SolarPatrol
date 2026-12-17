"""Format auto-detection and unified read/write entry points."""
from pathlib import Path

from src.core.logging import get_logger
from src.core.types import HEKFormat
from src.events.formats.json_format import encode_to_json, read_json_event_log
from src.events.formats.noaa_format import encode_to_noaa, read_event_log_flexible
from src.events.formats.tabbed_format import encode_to_tabbed, read_tabbed_event_log
from src.events.models import HEKLoadResult
from src.paths.output import OutputDirectories
from src.paths.parsing import parse_path

logger = get_logger("events.formats.dispatch")

_READERS = (read_json_event_log, read_tabbed_event_log, read_event_log_flexible)

_ENCODERS: dict[HEKFormat, tuple[str, callable]] = {
    "json": ("hek_events.json", lambda result: encode_to_json(result.events)),
    "tabbed": ("hek_events.txt", lambda result: encode_to_tabbed(result.events)),
    "noaa": ("hek_events.log", lambda result: encode_to_noaa(result.events, result.provider)),
}


def read_event_log(filepath: Path | str) -> tuple[list, str]:
    """Read an event log, auto-detecting JSON / tabbed / NOAA-style format."""
    filepath = parse_path(filepath)
    errors = []
    for reader in _READERS:
        try:
            logger.debug("Trying %s for %s.", reader.__name__, filepath)
            return reader(filepath)
        except Exception as exc:
            logger.debug("%s failed: %s.", reader.__name__, exc)
            errors.append(f"{reader.__name__}: {exc}")

    raise IOError(
        f'Cannot parse "{filepath}" as JSON, tabbed, or NOAA-style event log.\n'
        + "\n".join(errors)
    )


def save_hek_events(
        hek_result: HEKLoadResult,
        output_dirs: OutputDirectories,
        *,
        fmt: HEKFormat = "json",
) -> None:
    """Save HEK events to disk in the requested format."""
    fmt = fmt.lower()
    if fmt not in _ENCODERS:
        raise ValueError(f"Unknown export format requested: {fmt!r}; expected one of {list(_ENCODERS)}")

    filename, encode = _ENCODERS[fmt]
    out = output_dirs.txt / filename
    content = encode(hek_result)

    out.ensure_parent()
    out.path.write_text(content, encoding="utf-8")
    out.secure()
    logger.info("HEK events saved (%s): %s", fmt, out)
