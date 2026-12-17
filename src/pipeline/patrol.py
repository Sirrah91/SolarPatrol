"""Solar Patrol Pipeline."""
from src.config.env import initialize_environment
initialize_environment()

import gc
from datetime import datetime, timedelta
from pathlib import Path

from src.calibration.models import Calibration
from src.clouds.persistence import optional_cloud_appender
from src.config.solar_patrol import SolarPatrolConfig
from src.connectors.spase import SpaseProductSettings, write_spase_run
from src.core.decorators import safe_call
from src.core.logging import get_logger
from src.core.resources import log_mem, wait_for_resources
from src.events.formats.dispatch import save_hek_events
from src.events.hek_client import get_events
from src.events.models import HEKLoadResult, EventInstruction, EventLogEntry
from src.grouping.aggregates import min_file_time, max_file_time
from src.grouping.cloud_filter import filter_file_times_by_cloud
from src.grouping.filters import (
    filter_file_times_by_time, file_time_paths, filter_valid_groups
)
from src.grouping.grouping import compute_flare_time_groups
from src.grouping.models import FileTime
from src.grouping.ordering import sort_file_times
from src.io.discovery.fits import find_fits_files
from src.io.discovery.runtime_paths import discover_runtime_paths
from src.io.headers.utils import create_args_header
from src.paths.output import OutputDirectories, OutputFile, resolve_output_directories
from src.paths.parsing import parse_path
from src.pipeline.estimation import estimate_image_processing_time
from src.pipeline.exceptions import StopProcessingError, ManualTimeSelectionError
from src.pipeline.models import PipelineRunResult, ProcessGroupResult
from src.pipeline.processing import process_single_group
from src.pipeline.timing import PipelineTimer
from src.solar.models.instrument import Instrument
from src.time.extraction import get_observation_times
from src.time.parsing import parse_datetime
from src.time.formatting import format_datetime_to_order
from src.visual.video import create_video

logger = get_logger("pipeline.patrol")


# ---------------------------------------------------------------------------
# Filtering helpers  all operate on list[FileTime]
# ---------------------------------------------------------------------------

def _subsample(file_times: list[FileTime], n: int) -> list[FileTime]:
    """Select exactly *n* evenly-spaced entries from *file_times*."""
    import numpy as np
    idx = np.round(np.linspace(0, len(file_times) - 1, n)).astype(int)
    return [file_times[i] for i in idx]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run_solar_patrol(config: SolarPatrolConfig) -> PipelineRunResult:
    """
    Run the full Solar Patrol processing pipeline.

    Parameters
    ----------
    config : SolarPatrolConfig
        Master configuration object.

    Returns
    -------
    PipelineRunResult
        Summary of the run including per-group results, video, and txt paths.
    """
    log_mem("Start")
    wait_for_resources(min_mem_gb=4.0, min_idle_cores=1.5)

    timer = PipelineTimer()

    # --- Runtime host paths ---
    runtime   = discover_runtime_paths()
    cloud_log = runtime.cloud_log.path if getattr(runtime, "cloud_log", None) else None

    # --- Output directories ---
    output_dirs: OutputDirectories = resolve_output_directories(
        output_dir=config.output_dir,
        group="patrola",
        dir_mode=0o775,
        file_mode=0o664,
    )
    log_mem("After resolve_output_directories")

    # --- File discovery ---
    all_paths = find_fits_files(config.data_dir)
    if not all_paths:
        logger.warning(f"No FITS files found in {config.data_dir}")
        return PipelineRunResult(status="no_files", total_groups=0, successful=0)

    logger.info(f"Files to process before filtering: {len(all_paths)}")

    raw_times = get_observation_times(
        all_paths,
        use_fast_algorithms=config.timing.fast_time_extraction,
        max_workers=config.max_workers
    )
    all_file_times = FileTime.from_lists(all_paths, raw_times)

    # --- Time + cloud filtering ---
    from_dt = parse_datetime(config.from_time) or min_file_time(all_file_times)
    to_dt = parse_datetime(config.to_time) or max_file_time(all_file_times)

    file_times = filter_file_times_by_time(all_file_times, from_dt, to_dt)
    file_times = filter_file_times_by_cloud(
        file_times,
        cloud_log_path=cloud_log,
        use_cache=config.clouds.use_cache,
        threshold=config.clouds.clouds_threshold,
        thresholds=config.observation.instrument.cloud_thresholds,
    )

    if not file_times:
        logger.warning(f"No file times remain in window [{from_dt}, {to_dt}].")
        return PipelineRunResult(status="no_files", total_groups=0, successful=0)

    if config.max_input_frames and len(file_times) > config.max_input_frames:
        file_times = _subsample(file_times, config.max_input_frames)

    file_times = sort_file_times(file_times)

    log_mem("After file pre-filtering")

    # --- HEK events ---
    hek_result = get_events(
        event_file=config.event.hek_table_file,
        from_time=from_dt,
        to_time=to_dt,
        event_types=config.event.event_types,
        min_flare_class=config.event.min_flare_class,
        use_for_timing=not config.should_ignore_hek,
    )

    hek_result = hek_result.filter_valid()
    logger.info(hek_result.inline_str())

    if config.is_event_mode and not hek_result.is_empty:
        save_hek_events(hek_result, output_dirs, fmt="json")

    # --- Grouping ---
    groups = compute_flare_time_groups(
        file_times=file_times,
        events=hek_result.timed_events,
        config=config.timing,
    )
    groups = filter_valid_groups(groups)

    if not groups:
        return PipelineRunResult(status="no_groups", total_groups=0, successful=0)

    log_mem("After grouping")

    # ------------------------------------------------------------------
    # Shared resources (constructed once for the entire processing run)
    # ------------------------------------------------------------------

    # Calibration bundles all photometric corrections (dark, flat, etc.).
    calibration = Calibration.prepare(config.calibration)

    log_mem("Calibration and observation obs_setup initialised")

    inputs_header = create_args_header(args_dict=config.as_dict())

    active_groups = groups[max(config.start_from_index - 1, 0):]
    total         = len(groups)

    remaining_files = sum(len(group) for group in active_groups)
    remaining_groups = len(active_groups)

    records: list[ProcessGroupResult] = []

    logger.info(f"Prepared {remaining_groups} time groups containing {remaining_files} FITS files for processing.")
    logger.info("__NEW_GROUP_SPACER__")

    with optional_cloud_appender(
        cloud_log if cloud_log else None,
        flush_threshold=2000,
    ) as cloud_appender:

        # Use idx for 0-based step tracking (great for modulo math)
        for idx, group in enumerate(active_groups):
            # Map back to your custom start configuration index for the user display
            display_idx = config.start_from_index + idx

            logger.info(f"[{display_idx}/{total}] Processing group")
            log_mem("Group start")

            try:
                result = process_single_group(
                    group=group,
                    config=config,
                    output_dirs=output_dirs,
                    calibration=calibration,
                    hek_result=hek_result,
                    inputs_header=inputs_header,
                    cloud_appender=cloud_appender,
                    timer=timer,
                )
            except StopProcessingError:
                return PipelineRunResult(
                    status="requested_break",
                    total_groups=len(active_groups),
                    successful=len(records),
                    records=records,
                )
            except ManualTimeSelectionError:
                return PipelineRunResult(
                    status="manual_time_selection",
                    total_groups=len(active_groups),
                    successful=len(records),
                    records=records,
                )

            if result is not None:
                records.append(result)

            # 2. Subtract this group's assets AFTER processing is done
            remaining_files -= len(group)
            remaining_groups -= 1

            gc.collect()
            log_mem("Group end")

            logger.info("__NEW_GROUP_SPACER__")

            # --- PERIODIC TIME ESTIMATE UPDATE ---
            # Print an updated estimation every 10 groups
            if idx % 10 == 0 and remaining_groups > 0:
                estimate_image_processing_time(
                    total_files=remaining_files,
                    total_groups=remaining_groups,
                    timer=timer,
                )
                logger.info("__NEW_GROUP_SPACER__")

    logger.info(f"Processed {len(records)}/{total} groups successfully.")
    logger.info("__NEW_GROUP_SPACER__")

    if not records:
        return PipelineRunResult(
            status="no_valid_images",
            total_groups=len(active_groups),
            successful=len(records),
            records=records,
        )

    # --- Post-processing (event mode) ---
    video_file: OutputFile | None = None
    txt_file:   OutputFile | None = None

    if config.is_event_mode:
        video_file, txt_file = _create_event_outputs(
            records=records,
            config=config,
            output_dirs=output_dirs,
            hek_result=hek_result,
        )

    if config.upload_to_swesnet and records:
        _upload_swesnet(records[0], config.observation.instrument)

    if config.delete_raw_data:
        _delete_raw(file_time_paths(all_file_times))

    logger.info("__NEW_GROUP_SPACER__")
    logger.info("Pipeline processing complete. Compiling operational report.")
    if timer:
        logger.info(timer)

    run_result = PipelineRunResult(
        status="completed",
        total_groups=len(active_groups),
        successful=len(records),
        records=records,
        video_file=video_file,
        txt_file=txt_file,
    )
    # TODO tady to musi jit do nejake konkretni cesty, nemela by to byt jen outputdir jednoho behu...
    '''
    data_type = (
        "white_light"
        if config.observation.instrument.wavelength.name.lower() == "white light"
        else "narrow_band"
    )
    settings = SpaseProductSettings(
        data_type=data_type,
        naming_authority="TODO-NAMING-AUTHORITY",
        instrument_name=config.observation.instrument.code,
    )

    logger.info("Updating connectors")
    write_spase_run(
        result=run_result,
        settings=settings,
        observation=config.observation,
        calibration=calibration,
    )
    '''
    return run_result


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

@safe_call(default=(None, None), logger=logger)
def _create_event_outputs(
        records: list[ProcessGroupResult],
        config: SolarPatrolConfig,
        output_dirs: OutputDirectories,
        hek_result: HEKLoadResult,
) -> tuple[OutputFile | None, OutputFile | None]:
    """Orchestrate post-processing outputs: video, instruction file, and report."""
    first_dt = min(
        (r.obs_time for r in records if r.obs_time is not None),
        default=None,
    )
    if first_dt is None:
        logger.warning("No valid observation times in records  skipping event outputs.")
        return None, None

    video_file = _create_video_output(config, output_dirs, first_dt)
    txt_file = _create_text_outputs(records, config, output_dirs, hek_result, first_dt)

    return video_file, txt_file


@safe_call(default=None, logger=logger)
def _create_video_output(
        config: SolarPatrolConfig,
        output_dirs: OutputDirectories,
        first_dt: datetime,
) -> OutputFile | None:
    """Create the video from all processed FITS files."""
    if config.video.fps <= 0:
        return None

    all_fits = sorted(output_dirs.fits.path.glob("*.fits"))
    if not all_fits:
        return None

    video_stem = (
        f"{config.observation.instrument.code}_l0_"
        f"{format_datetime_to_order(first_dt, order=0, dt_fmt='%Y%m%d')}"
    )
    out_video = (output_dirs.video / video_stem).with_suffix(config.video.format)

    return create_video(filenames=[parse_path(f) for f in all_fits], output_file=out_video, config=config.video)


@safe_call(default=None, logger=logger)
def _create_text_outputs(
        records: list[ProcessGroupResult],
        config: SolarPatrolConfig,
        output_dirs: OutputDirectories,
        hek_result: HEKLoadResult,
        first_dt: datetime,
) -> OutputFile | None:
    """Create instruction file and processing report."""
    from src.events.instruction_file import write_event_instruction_file
    from src.events.report import write_event_report

    date_stem = format_datetime_to_order(first_dt, order=0, dt_fmt="%Y_%m_%d")

    txt_file: OutputFile | None = None

    # --- Instruction file ---
    instructions = _build_event_instructions(
        events=hek_result.events,
        records=records,
        config=config,
    )
    if instructions:
        out_txt = output_dirs.txt / f"{date_stem}_{config.observation.instrument.code}_event-list.txt"
        txt_file = write_event_instruction_file(
            output_file=out_txt,
            instructions=instructions,
            instrument=config.observation.instrument,
        )

    # --- Processing report ---
    out_report = output_dirs.txt / f"{date_stem}_{config.observation.instrument.code}_report.txt"
    write_event_report(
        output_file=out_report,
        records=records,
        events=hek_result.events if not hek_result.is_empty else None,
        instrument=config.observation.instrument,
    )

    return txt_file


@safe_call(default=[], logger=logger)
def _build_event_instructions(
        events: list[EventLogEntry],
        records: list[ProcessGroupResult],
        config: SolarPatrolConfig,
) -> list[EventInstruction]:
    """
    Map raw events and execution records to legacy-compatible instruction models.

    Applies configuration margins to event windows and anchors metrics over
    the actual processed file baseline.
    """
    valid_obs_times = [r.obs_time for r in records if r.obs_time is not None]
    if not valid_obs_times or not events:
        return []

    obs_start = min(valid_obs_times)
    obs_end = max(valid_obs_times)

    margin_before = timedelta(seconds=config.timing.duration_before_event_sec)
    margin_after = timedelta(seconds=config.timing.duration_after_event_sec)

    instructions = []
    for event in events:
        # Calculate raw padded target window
        raw_padded_start = event.start_time - margin_before
        raw_padded_end = event.end_time + margin_after

        # Clamp boundaries strictly to the actual physical session bounds
        data_start = max(raw_padded_start, obs_start)
        data_end = min(raw_padded_end, obs_end)

        # Count frames strictly contained within this expanded, clamped window
        frame_count = sum(data_start <= t <= data_end for t in valid_obs_times)

        # Resolve the event-type token to pass to our cadence calculator
        cadence_label = config.timing.get_event_cadence(event.event_type)

        instructions.append(
            EventInstruction(
                event=event,
                data_start=data_start,
                data_end=data_end,
                frame_count=frame_count,
                cadence_sec=cadence_label,
                instrument_code=config.observation.instrument.code
            )
        )

    return instructions


def _upload_swesnet(result: ProcessGroupResult, instrument: Instrument) -> None:
    """Upload the first processed result to SWESNET."""
    from src.upload.swesnet import upload_image_to_swesnet
    logger.debug(f"Uploading to SWESNET")
    upload_image_to_swesnet(
        fits_file=result.fits_file.path,
        jpg_file=result.jpg_file.path if result.jpg_file else None,
        datetime_obs=result.obs_time,
        instrument=instrument,
    )


def _delete_raw(paths: list[Path]) -> None:
    """Delete raw input files after successful processing."""
    from src.paths.filesystem import remove_if_exists
    logger.info(f"Deleting {len(paths)} raw files.")
    for p in paths:
        remove_if_exists(p)
