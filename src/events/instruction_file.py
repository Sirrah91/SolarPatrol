"""Event Instruction File Writer."""
import numpy as np
from datetime import datetime

from src.core.logging import get_logger
from src.core.strings import plural
from src.core.types import CadenceValue
from src.events.models import EventInstruction
from src.events.utils import clean_text
from src.paths.filesystem import is_file
from src.paths.output import OutputFile
from src.solar.models.instrument import Instrument
from src.time.formatting import format_datetime_to_order

logger = get_logger("events.instruction_file")

_SEP_WIDTH = 93


def write_event_instruction_file(
        output_file: OutputFile,
        instructions: list[EventInstruction],
        *,
        instrument: Instrument,
        append: bool = True,
) -> OutputFile:
    """
    Write the legacy-style event instruction file.

    Parameters
    ----------
    output_file : OutputFile
        Destination with group and permission settings.
    instructions : list[EventInstruction]
        Prepared event instructions.
    instrument: Instrument
        Instrument used for the observation
    append : bool, optional
        If ``True`` and the file exists, append a new block separated by a
        horizontal rule.  If ``False``, overwrite.

    Returns
    -------
    OutputFile
    """
    output_file.ensure_parent()

    rows = _build_header()

    if append and is_file(output_file.path):
        existing = output_file.path.read_text(encoding="utf-8").splitlines()
        while existing and not existing[-1].strip():
            existing.pop()
        if existing:
            rows = existing
            rows.append("-" * _SEP_WIDTH)

    sid = 0
    for instruction in instructions:
        row = _format_instruction_row(
            sid=sid, instruction=instruction, instrument=instrument
        )
        if row is None:
            continue
        rows.append(row)
        sid += 1

    output_file.path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    output_file.secure()
    logger.info("Instruction file written: %s", output_file)
    return output_file


def _build_header() -> list[str]:
    return [
        "DATE  - YYYYMMDD (year, month, day)",
        "DATA  - time of our datasets",
        "ID    - ID of sequence",
        "BEG   - beginning of event UT",
        "MAX   - maximum of event UT",
        "END   - end of event UT",
        "PEAK  - maximum of GOES peak",
        "REG   - region NOAA or coordinates",
        "LOC   - location - Stonyhurst",
        "INS   - instrument_code",
        "CAD   - cadence sec/img",
        "NOTE",
        "-" * _SEP_WIDTH,
        " ",
        (
            f"{'DATE':8}  {'DATA':17}  {'ID':3}  {'BEG':4}  {'MAX':4}  "
            f"{'END':4}  {'PEAK':4}  {'REG':5}  {'LOC':6}  {'INS':4}  "
            f"{'CAD':8}  {'NOTE'}"
        ),
    ]


def _format_instruction_row(
        sid: int,
        instruction: EventInstruction,
        *,
        instrument: Instrument,
) -> str | None:
    if instruction.frame_count <= 0:
        return None
    if instruction.data_start is None or instruction.data_end is None:
        return None

    event = instruction.event
    date = _fmt_date(instruction.data_start)
    data_range = (
        f"{format_datetime_to_order(instruction.data_start, order=0, dt_fmt='%H:%M:%S')}"
        f"-"
        f"{format_datetime_to_order(instruction.data_end, order=0, dt_fmt='%H:%M:%S')}"
    )

    return (
        f"{date:8}  {data_range:17}  {str(sid):3}  "
        f"{_fmt_hhmm(event.start_time):4}  "
        f"{_fmt_hhmm(event.peak_time):4}  "
        f"{_fmt_hhmm(event.end_time):4}  "
        f"{clean_text(event.flare_class, default='-') :4}  "
        f"{clean_text(event.region_number, default='-') :5}  "
        f"{clean_text(event.coordinates, default='-') :6}  "
        f"{instrument.code}  "
        f"{_fmt_cadence(instruction.cadence_sec):8}  "
        f"{plural(n=instruction.frame_count, word='fits_image', suffix='s')}"
    )


def _fmt_date(value: datetime | str | None) -> str:
    return format_datetime_to_order(value, order=0, dt_fmt="%Y%m%d", fallback="-")


def _fmt_hhmm(value: datetime | str | None) -> str:
    return format_datetime_to_order(value, order=0, dt_fmt="%H%M", fallback="-")


def _fmt_cadence(value: CadenceValue) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, float) and np.isfinite(value):
        return f"{value:.0f}"
    return "-"
