"""Observation Time Extraction."""
from datetime import datetime

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re

from src.core.constants import MAX_WORKERS_DEFAULT
from src.core.logging import get_logger
from src.core.resources import adjust_workers_for_resources
from src.time.filenames import time_from_filename
from src.time.fits import time_from_header
from src.time.parsing import parse_datetime

logger = get_logger("time.extraction")

_FRAME_NUMBER_PATTERN = re.compile(r"-(\d+)\.fits$", re.IGNORECASE)


def _extract_frame_number(filename: Path) -> int | None:
    """Extract the trailing frame counter from a filename, e.g. '-00001.fits' -> 1."""
    m = _FRAME_NUMBER_PATTERN.search(filename.name)
    return int(m.group(1)) if m else None


def _disambiguate_same_second_times(
        filenames: list[Path],
        times: list[datetime | None],
) -> list[datetime | None]:
    """
    Assign fractional seconds to files sharing an identical timestamp.

    Within each run of consecutive files with the same whole-second time,
    fractional offsets are derived from the frame-number suffix so that
    ordering is preserved without opening any FITS headers.

    Files with ``time=None`` or no parseable frame number are left unchanged.
    """
    result = list(times)
    i = 0
    while i < len(result):
        if result[i] is None:
            i += 1
            continue

        # Find the run of consecutive identical timestamps
        j = i + 1
        while j < len(result) and result[j] == result[i]:
            j += 1

        if j - i > 1:  # only act on actual collisions
            frame_numbers = [_extract_frame_number(filenames[k]) for k in range(i, j)]
            if all(n is not None for n in frame_numbers):
                min_fn = min(frame_numbers)
                max_fn = max(frame_numbers)
                span = max_fn - min_fn + 1

                for k, fn in zip(range(i, j), frame_numbers):
                    frac = (fn - min_fn) / span if span > 0 else 0.0
                    result[k] = result[k].replace(
                        microsecond=min(int(frac * 1_000_000), 999_999)  # the min here as a safety guard
                    )
        i = j

    return result


def _read_header_time(args: tuple[Path, int]) -> datetime | None:
    """Module-level wrapper for ProcessPoolExecutor  lambdas cannot be pickled."""
    filename, hdu_index = args
    return time_from_header(filename, hdu_index=hdu_index)


def get_observation_times(
        filenames: list[Path],
        *,
        hdu_index: int = -1,
        use_fast_algorithms: bool = False,
        max_workers: int = MAX_WORKERS_DEFAULT,
) -> list[datetime | None]:
    """
    Extract observation times from filenames and/or FITS headers.

    Parameters
    ----------
    filenames : list[Path]
        Input FITS filenames.
    use_fast_algorithms : bool, optional
        ``True`` → parse times from filenames only (fast, second precision).
        ``False`` → read DATE-OBS from FITS headers (slow, microsecond precision).
        Header reads are parallelised across *max_workers* threads.
    hdu_index : int, optional
        HDU index used when reading FITS headers.
    max_workers : int, optional
        Number of threads for parallel header reads (ignored when
        *use_fast_algorithms* is ``True``).

    Returns
    -------
    list[datetime | None]
        One entry per input file; ``None`` where extraction failed.
    """
    logger.debug(
        f"Extracting times from {len(filenames)} files "
        f"(use_fast_algorithms={use_fast_algorithms})"
    )

    if use_fast_algorithms:
        times: list[datetime | None] = []
        failed_filename = 0

        for filename in filenames:
            obs_time = time_from_filename(filename)

            if obs_time is None:
                failed_filename += 1
                obs_time = time_from_header(filename, hdu_index=hdu_index)
                if obs_time is not None:
                    obs_time = obs_time.replace(microsecond=0)

            times.append(parse_datetime(obs_time))

        if failed_filename:
            logger.debug(f"Filename parsing failed for {failed_filename} files.")

        times = _disambiguate_same_second_times(filenames, times)
        return times

    _max_workers = adjust_workers_for_resources(
        requested=max_workers, mem_per_worker_gb=0.3, reserve_cores=1.0,
    )
    with ProcessPoolExecutor(max_workers=_max_workers) as pool:
        return [
            parse_datetime(t)
            for t in pool.map(
                _read_header_time,
                [(f, hdu_index) for f in filenames],
            )
        ]
