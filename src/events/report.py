"""Event Report Writer."""
from datetime import datetime, timezone

from src.core.metadata import VERSION
from src.core.logging import get_logger
from src.core.strings import parse_unit
from src.events.models import EventLogEntry
from src.paths.output import OutputFile
from src.pipeline.models import ProcessGroupResult
from src.solar.models.instrument import Instrument
from src.time.formatting import format_datetime_to_order

logger = get_logger("events.report")

_SEP_WIDTH = 80


def write_event_report(
        output_file: OutputFile,
        records: list[ProcessGroupResult],
        *,
        instrument: Instrument,
        events: list[EventLogEntry] | None = None,
        run_datetime: datetime | None = None,
        pipeline_version: str = VERSION,
) -> OutputFile:
    """
    Write a human-readable processing summary.

    Parameters
    ----------
    output_file : OutputFile
        Destination with group and permission settings.
    records : list[ProcessGroupResult]
        Per-group processing results from the pipeline.
    instrument: Instrument
        Instrument used for the observation.
    events : list[EventLogEntry] or None, optional
        HEK events for context. When provided, the header shows event count.
    run_datetime : datetime, optional
        Pipeline run timestamp; defaults to ``utcnow()``.
    pipeline_version : str, optional

    Returns
    -------
    OutputFile
    """
    output_file.ensure_parent()

    if run_datetime is None:
        run_datetime = datetime.now(timezone.utc)

    first_dt = min(
        (r.obs_time for r in records if r.obs_time is not None),
        default=None,
    )
    date_obs = format_datetime_to_order(
        first_dt, order=0, dt_fmt="%Y-%m-%d", fallback="N/A"
    )

    sep = "=" * _SEP_WIDTH
    lines: list[str] = [
        sep,
        "  Solar Patrol  Processing Summary",
        f"  Wavelength   : {parse_unit(instrument.wavelength.wavelength)}",
        f"  Date (obs.)  : {date_obs}",
        f"  Run at       : {format_datetime_to_order(run_datetime, order=0, dt_fmt='%Y-%m-%dT%H:%M:%S UTC')}",
        f"  Pipeline ver : {pipeline_version}",
        sep,
        f"  Groups total : {len(records)}",
    ]

    if events is not None:
        lines.append(f"  Events       : {len(events)}")

    quality_scores = [r.quality_score for r in records]
    cloud_scores = [r.cloud_score for r in records]
    if quality_scores:
        lines += [
            f"  Quality      : mean={sum(quality_scores)/len(quality_scores):.3f}  "
            f"best={max(quality_scores):.3f}  worst={min(quality_scores):.3f}",
            f"  Cloud score  : mean={sum(cloud_scores)/len(cloud_scores):.3f}  "
            f"best={min(cloud_scores):.3f}  worst={max(cloud_scores):.3f}",
        ]

    lines += [sep, ""]

    for i, record in enumerate(records, start=1):
        obs = _fmt_time(record.obs_time)
        quality = f"{record.quality_score:.3f}"
        cloud = f"{record.cloud_score:.3f}"
        out_path = str(record.fits_file.path) if record.fits_file else "-"
        jpg_path = str(record.jpg_file.path) if record.jpg_file else "-"

        lines += [
            "-" * _SEP_WIDTH,
            f"  Group {i:>4d}",
            f"  Obs time     : {obs}",
            f"  Quality      : {quality}",
            f"  Cloud score  : {cloud}",
            f"  FITS         : {out_path}",
            f"  JPEG         : {jpg_path}",
            "",
        ]

    lines += [sep, "", ""]
    output_file.path.write_text("\n".join(lines), encoding="utf-8")
    output_file.secure()
    logger.info("Event report written: %s", output_file)

    return output_file


def _fmt_time(value: datetime | str | None) -> str:
    return format_datetime_to_order(value, order=0, dt_fmt="%H:%M:%S", fallback="-")
