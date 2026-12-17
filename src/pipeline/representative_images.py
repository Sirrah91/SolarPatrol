"""Representative-image selection pipeline.

Ties together runtime discovery, FITS enumeration, observation-time
extraction, time-window filtering, and cloud-aware representative-image
selection, then copies the selected files to the configured output
directory.
"""
import shutil
from pathlib import Path

from src.config.representative_images import RepresentativeImagesConfig
from src.core.logging import get_logger
from src.grouping.models import FileTime
from src.grouping.aggregates import min_file_time, max_file_time
from src.grouping.cloud_filter import filter_file_times_by_cloud
from src.grouping.filters import filter_file_times_by_time
from src.grouping.representative_images import select_representative_images
from src.io.discovery.runtime_paths import discover_runtime_paths
from src.io.discovery.fits import find_fits_files
from src.time.extraction import get_observation_times
from src.time.parsing import parse_datetime
from src.paths.filesystem import mkdir

logger = get_logger("pipelines.representative_images")


def run_representative_image_selection(config: RepresentativeImagesConfig) -> list[Path]:
    """
    Select representative images across a time window and copy them to
    ``config.output.output_dir``.

    Steps
    -----
    1. Discover host runtime paths (cloud log location).
    2. Enumerate FITS files under ``config.input.data_dir``.
    3. Extract observation times for every file.
    4. Restrict to ``[config.from_time, config.to_time]`` (defaulting to
       the full observed range when either bound is unset).
    5. Select up to ``config.parts`` representative images via
       :func:`~src.grouping.representative_images.select_representative_images`.
    6. Copy the selected files into ``config.output.output_dir``.

    Parameters
    ----------
    config
        Must provide: ``config.input.data_dir``, ``max_workers``, ``parts``,
        ``bucket_strategy``, ``config.output.output_dir``, ``from_time``, ``to_time``, and
        ``use_fast_algorithms``.

    Returns
    -------
    list[Path]
        Destination paths of the copied representative images, in the
        same order as :func:`select_representative_images` returned them
        (chronological by bucket).
    """
    runtime = discover_runtime_paths()
    cloud_log_path = runtime.cloud_log.path if getattr(runtime, "cloud_log", None) else None

    all_paths = find_fits_files(config.input.data_dir)
    if not all_paths:
        logger.warning(f"No FITS files found in {config.input.data_dir}")
        return []

    raw_times = get_observation_times(
        all_paths,
        use_fast_algorithms=config.use_fast_algorithms,
        max_workers=config.max_workers,
    )
    all_file_times = FileTime.from_lists(all_paths, raw_times)

    # --- Time + cloud filtering ---
    from_dt = parse_datetime(config.from_time) or min_file_time(all_file_times)
    to_dt = parse_datetime(config.to_time) or max_file_time(all_file_times)

    file_times = filter_file_times_by_time(all_file_times, from_dt, to_dt)
    file_times = filter_file_times_by_cloud(
        file_times,
        cloud_log_path=cloud_log_path,
        use_cache=config.clouds_threshold < float("inf"),
        threshold=config.clouds_threshold,
        thresholds=None,
    )

    if not file_times:
        logger.warning(f"No file times remain in window [{from_dt}, {to_dt}].")
        return []

    selected = select_representative_images(
        file_times=file_times,
        parts=config.parts,
        strategy=config.bucket_strategy,
    )

    if not selected:
        logger.warning("No representative images were selected.")
        return []

    # --- Copy to outdir ---------------------------------------------------
    outdir = Path(config.output.output_dir)
    mkdir(outdir, is_file_path=False)

    destinations: list[Path] = []
    for ft in selected:
        dest = outdir / ft.path.name
        shutil.copy2(ft.path, dest)
        destinations.append(dest)

    logger.debug(f"Copied {len(destinations)} representative images to {outdir}.")

    return destinations
