"""Tab-separated (legacy queried) event-log format."""
from pathlib import Path

import pandas as pd

from src.core.logging import get_logger
from src.events.formats.common import parse_time_against_date, pad_field
from src.events.models import EventLogEntry
from src.events.utils import clean_text, normalize_region
from src.paths.parsing import parse_path
from src.time.formatting import format_datetime_to_order
from src.time.parsing import parse_datetime

logger = get_logger("events.formats.tabbed")

_W_EVENT = 6
_W_GNAME = 21
_W_START = 21
_W_END = 10
_W_PEAK = 10
_W_FLARE = 6


def read_tabbed_event_log(filepath: Path | str) -> tuple[list[EventLogEntry], str]:
    """
    Parse a tab-separated solar event log.

    Expected columns: Event, EName, Begin, End, Max, FL_GOESCls, Loc
    Parses as much as possible per-row; missing/unparseable fields become None.

    Returns
    -------
    entries : list[EventLogEntry]
    creator : str
        Always "Queried".
    """
    filepath = parse_path(filepath)
    creator = "Queried"

    df = pd.read_csv(
        filepath,
        sep=r"\t| {2,}",
        header=None,
        engine="python",
        skipinitialspace=True,
        skip_blank_lines=True,
    )

    if df.empty:
        return [], creator

    if df.shape[1] < 7:
        raise ValueError(
            f"Tabbed event log has too few columns ({df.shape[1]}). Expected at least 7."
        )

    df = df.iloc[:, :7].copy()
    df.columns = [
        "Event", "EName", "event_starttime", "event_endtime",
        "event_peaktime", "fl_goescls", "event_coord",
    ]

    df["event_starttime"] = df["event_starttime"].apply(parse_datetime)

    base_date = [
        dt.strftime("%Y/%m/%d") if dt is not None else None
        for dt in df["event_starttime"]
    ]

    for col in ("event_endtime", "event_peaktime"):
        df[col] = [parse_time_against_date(v, bd) for v, bd in zip(df[col], base_date)]

    df["fl_goescls"] = [clean_text(c, default="-") for c in df["fl_goescls"]]
    df["event_type"] = ["FL" if cls != "-" else "-" for cls in df["fl_goescls"]]

    df["ar_noaanum"] = (
        df["event_coord"]
        .astype(str)
        .str.extract(r"\(\s*(\d+)\s*\)")
        .fillna("-")
        .iloc[:, 0]
    )

    df["event_coord"] = (
        df["event_coord"]
        .astype(str)
        .str.replace(r"\s*\(\s*\d*\s*\)", "", regex=True)
        .str.strip()
    )

    entries = [
        EventLogEntry(
            start_time=parse_datetime(row.event_starttime),
            peak_time=parse_datetime(row.event_peaktime),
            end_time=parse_datetime(row.event_endtime),
            flare_class=clean_text(row.fl_goescls),
            event_type=clean_text(row.event_type),
            region_number=normalize_region(row.ar_noaanum),
            coordinates=clean_text(row.event_coord),
            sol_id=clean_text("-"),
        )
        for row in df.itertuples(index=False)
    ]

    logger.debug("Tabbed log parsed: %d events from %s.", len(entries), filepath)
    return entries, creator


def encode_to_tabbed(events: list[EventLogEntry]) -> str:
    lines = []
    for i, e in enumerate(events, start=1):
        start = format_datetime_to_order(e.start_time, dt_fmt="%Y/%m/%d %H:%M:%S", fallback="-")
        end = format_datetime_to_order(e.end_time, dt_fmt="%H:%M:%S", fallback="-")
        peak = format_datetime_to_order(e.peak_time, dt_fmt="%H:%M:%S", fallback="-")
        gname = format_datetime_to_order(e.start_time, dt_fmt="%Y%m%d_%H%M", fallback="00000000_0000")

        flare_cls = clean_text(e.flare_class, default="-")
        reg_str = f"({clean_text(e.region_number, default='-')})"
        coord = clean_text(e.coordinates, default="")
        loc = f"{coord} {reg_str}".strip()

        ename = f"gev_{gname}"

        event_line = (
            f"{pad_field(str(i), _W_EVENT, label='Event')}"
            f"{pad_field(ename, _W_GNAME, label='EName')}"
            f"{pad_field(start, _W_START, label='Begin')}"
            f"{pad_field(end, _W_END, label='End')}"
            f"{pad_field(peak, _W_PEAK, label='Max')}"
            f"{pad_field(flare_cls, _W_FLARE, label='GOESCls')}"
            f"{loc}"
        ).strip()
        lines.append(event_line)

    return "\n".join(lines)
