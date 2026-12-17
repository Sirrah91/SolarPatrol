"""NOAA-style (flexible) event-log format."""
from datetime import datetime
from pathlib import Path
import re

import pandas as pd

from src.core.logging import get_logger
from src.events.formats import goes
from src.events.formats.common import (
    detect_creator,
    extract_date_prefix,
    find_header_line,
    parse_time_against_date,
    pad_field,
)
from src.events.models import EventLogEntry
from src.events.utils import clean_text, normalize_region
from src.paths.parsing import parse_path
from src.time.formatting import format_datetime_to_order
from src.time.parsing import parse_datetime

logger = get_logger("events.formats.noaa")

_W_EVENT = 8         # fits "#Event" label and "9999 +" body content + gap
_W_TIME = 7           # fits "Begin"/"Max"/"End" + "HHMM" + gap
_W_OBS = 5
_W_Q = 3
_W_TYPE = 6           # fits "Type" + "XRA"/"FL" + gap
_W_LOC = 10           # fits "Loc/Frq" label + "S16E81" + gap
_W_PARTICULARS = 18
_W_REG = 6            # fits "Reg#" label + "0010" + gap

_NOAA_HEADER = (
        pad_field("#Event", _W_EVENT, label="Event")
        + pad_field("Begin", _W_TIME, label="Begin")
        + pad_field("Max", _W_TIME, label="Max")
        + pad_field("End", _W_TIME, label="End")
        + pad_field("Obs", _W_OBS, label="Obs")
        + pad_field("Q", _W_Q, label="Q")
        + pad_field("Type", _W_TYPE, label="Type")
        + pad_field("Loc/Frq", _W_LOC, label="Loc/Frq")
        + pad_field("Particulars", _W_PARTICULARS, label="Particulars")
        + pad_field("Reg#", _W_REG, label="Reg#")
).strip()
_NOAA_RULE = "#" + "-" * (len(_NOAA_HEADER) - 1)


def _parse_noaa_time(value: str | None, date_prefix: datetime) -> datetime | None:
    """Parse a NOAA-style 'HHMM' (optionally letter-prefixed) column."""
    text = clean_text(value)
    if text is None:
        return None
    if text[0].isalpha():
        text = text[1:]
    if ":" not in text:
        text = text.zfill(4)
        text = f"{text[:2]}:{text[2:]}"
    return parse_time_against_date(text, date_prefix.strftime("%Y/%m/%d"))


def _is_coordinate_like(value: str) -> bool:
    """Heuristic: heliographic coords look like 'S16E81' / 'N05W30', not bare numbers or ranges."""
    return bool(re.match(r"^[NS]\d{1,2}[EW]\d{1,3}$", value.strip()))


def read_event_log_flexible(filepath: Path | str) -> tuple[list[EventLogEntry], str]:
    """Parse a NOAA-style or loosely formatted solar event log."""
    filepath = parse_path(filepath)

    with filepath.open("r", encoding="utf-8", errors="replace") as fh:
        lines = [line.rstrip("\n") for line in fh if line.strip()]

    creator = detect_creator(lines)
    date_prefix = extract_date_prefix(lines)
    if date_prefix is None:
        raise ValueError("No valid ':Date:' line found in the event log.")

    header_line = find_header_line(lines)
    if header_line is None:
        raise ValueError("No header line (starting with '#') found.")

    col_names = re.split(
        r"\s{2,}",
        header_line.lstrip("#").replace("Reg#", "Reg").strip(),
    )

    rows = []
    for line in lines:
        if line.startswith("#") or line.startswith(":"):
            continue
        stripped = line.strip()
        if not stripped or set(stripped) == {"-"}:
            continue

        parts = re.split(r"\s{2,}", line.strip(), maxsplit=8)
        if len(parts) < 9:
            parts += [None] * (9 - len(parts))
            parts.append("")

        last = parts.pop()
        if re.search(r"\s+\d{4}$", last):
            particulars, reg = last.rsplit(maxsplit=1)
        else:
            particulars, reg = last, None

        parts += [particulars.strip(), reg]
        parts += [None] * (len(col_names) - len(parts))
        rows.append(parts)

    df = pd.DataFrame(rows, columns=col_names)

    for col in ("Begin", "Max", "End"):
        if col in df.columns:
            df[col] = df[col].apply(lambda t: _parse_noaa_time(t, date_prefix), )

    if "Particulars" in df.columns:
        df["fl_goescls"] = df["Particulars"].astype(str).apply(goes.extract_classification, )
    else:
        df["fl_goescls"] = "-"

    df["event_type"] = ["FL" if cls != "-" else "-" for cls in df["fl_goescls"]]

    if "Loc/Frq" in df.columns:
        raw_loc = df["Loc/Frq"].apply(clean_text, )
        df["event_coord"] = [
            v if v is not None and _is_coordinate_like(v) else "-"
            for v in raw_loc
        ]
    else:
        df["event_coord"] = "-"

    rename = {"Begin": "event_starttime", "Max": "event_peaktime", "End": "event_endtime", "Reg": "ar_noaanum"}
    df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})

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

    logger.debug("Flexible log parsed: %d events from %s.", len(entries), filepath)
    return entries, creator


def encode_to_noaa(events: list[EventLogEntry], creator: str) -> str:
    if not events:
        raise ValueError("Cannot encode an empty event list to NOAA format (no date to anchor the header).")

    anchor = next((e for e in events if e.start_time is not None), None)
    date_str = format_datetime_to_order(
        anchor.start_time if anchor else None, dt_fmt="%Y %m %d", fallback="0000 00 00"
    )

    lines = [f":Created: {creator}", f":Date: {date_str}", "#", _NOAA_HEADER, _NOAA_RULE]

    for i, e in enumerate(events, start=1):
        b_str = format_datetime_to_order(e.start_time, dt_fmt="%H%M", fallback="-")
        m_str = format_datetime_to_order(e.peak_time, dt_fmt="%H%M", fallback="-")
        e_str = format_datetime_to_order(e.end_time, dt_fmt="%H%M", fallback="-")

        particulars_str = goes.format_particulars(e.flare_class)
        coord = clean_text(e.coordinates, default="-")
        event_type = clean_text(e.event_type, default="-")

        reg_num = clean_text(e.region_number)
        reg_field = f"{int(reg_num):04d}" if reg_num and reg_num.isdigit() else ""

        event_line = (
            f"{pad_field(str(i) + ' +', _W_EVENT, label='Event')}"
            f"{pad_field(b_str, _W_TIME, label='Begin')}"
            f"{pad_field(m_str, _W_TIME, label='Max')}"
            f"{pad_field(e_str, _W_TIME, label='End')}"
            f"{pad_field('SPS', _W_OBS, label='Obs')}"
            f"{pad_field('-', _W_Q, label='Q')}"
            f"{pad_field(event_type, _W_TYPE, label='Type')}"
            f"{pad_field(coord, _W_LOC, label='Loc/Frq')}"
            f"{pad_field(particulars_str, _W_PARTICULARS, label='Particulars')}"
            f"{pad_field(reg_field, _W_REG, label='Reg#')}"
        ).strip()
        lines.append(event_line)

    return "\n".join(lines)
