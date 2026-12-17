"""Cloud-based filtering for collections of FileTime objects.

Uses the cloud assessment log to remove candidates classified as cloudy.

Supports both direct filename matching and indirect matching through
the ORIGFILE header keyword of processed FITS files.

Optimised for the common bimodal access pattern: either most candidates
are logged directly under their own filenames, or their cloud assessments
are recorded under the original raw filenames.
"""

from pathlib import Path

from astropy.io import fits

from src.clouds.models import CloudScoreThresholds
from src.core.decorators import safe_call
from src.core.logging import get_logger
from src.grouping.models import FileTime
from src.io.discovery.runtime_paths import CloudAssessmentLog
from src.io.utils import data_origin
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path


logger = get_logger("grouping.cloud_filter")

DEFAULT_ORIGFILE_PROBE_SIZE = 32


def _read_origfile_basename(path: Path) -> str | None:
    """
    Read the original filename from a FITS header.

    Returns its basename, or None if the header cannot be read
    or the ORIGFILE keyword is missing.
    """
    try:
        header = fits.getheader(path, ext=-1)
    except (OSError, ValueError) as e:
        logger.debug(f"Could not read ORIGFILE header from {path}: {e}")
        return None

    origfile = header.get("ORIGFILE")

    if origfile is None:
        logger.debug(f"No ORIGFILE keyword found in header of {path}")
        return None

    # Handle both POSIX and Windows paths.
    basename = str(origfile).replace("\\", "/").rsplit("/", 1)[-1]

    return basename or None


@safe_call(default=None, logger=logger)
def _try_cloud_filtering(
        file_times: list[FileTime],
        cloud_log_path: Path,
        *,
        threshold: float,
        thresholds: CloudScoreThresholds | None = None,
        origfile_probe_size: int | None = DEFAULT_ORIGFILE_PROBE_SIZE,
) -> list[FileTime]:
    """
    Remove candidates classified as cloudy using the assessment log.

    First identifies cloudy and logged filenames using the two cached
    filename sets. Candidates absent from the log are considered for
    the ORIGFILE fallback.

    A small probe determines whether the ORIGFILE fallback is applicable
    before opening headers for all remaining unresolved candidates.
    """

    log = CloudAssessmentLog(path=cloud_log_path)
    log.refresh()

    if not log.has_entries:
        return file_times

    # --- Pass 1: obtain the cached filename sets -------------------------
    cloudy_filenames = log.get_cloudy_filenames(
        threshold=threshold,
        thresholds=thresholds,
    )

    # Nothing can be removed, including through ORIGFILE.
    if not cloudy_filenames:
        return file_times

    logged_filenames = log.get_logged_filenames()

    keep = [True] * len(file_times)
    unresolved: list[tuple[int, FileTime]] = []

    # --- Pass 2: direct filename matching --------------------------------
    for i, ft in enumerate(file_times):
        filename = ft.path.name

        if filename in cloudy_filenames:
            keep[i] = False
            logger.debug(f"Pre-filtered as cloudy (direct log): {filename}")

        elif filename not in logged_filenames:
            unresolved.append((i, ft))

        # Otherwise, the file is logged and not cloudy. Keep it without
        # attempting an ORIGFILE lookup.

    if not unresolved:
        return [
            ft for i, ft in enumerate(file_times)
            if keep[i]
        ]

    # --- Pass 3: determine whether ORIGFILE fallback is applicable -------
    first_path = unresolved[0][1].path

    try:
        header = fits.getheader(first_path, ext=-1)
    except (OSError, ValueError) as e:
        logger.debug(
            f"Could not inspect data origin of {first_path}; "
            f"skipping ORIGFILE fallback: {e}"
        )
        return [
            ft for i, ft in enumerate(file_times)
            if keep[i]
        ]

    origin = data_origin(header)

    if str(origin).lower() != "python":
        return [
            ft for i, ft in enumerate(file_times)
            if keep[i]
        ]

    # --- Pass 4: probe a small sample ------------------------------------
    if origfile_probe_size is None:
        probe = unresolved
        rest = []
    else:
        probe = unresolved[:origfile_probe_size]
        rest = unresolved[origfile_probe_size:]

    probe_hits = 0

    for i, ft in probe:
        origfile = _read_origfile_basename(ft.path)

        if origfile is None or origfile not in logged_filenames:
            continue

        probe_hits += 1

        if origfile in cloudy_filenames:
            keep[i] = False
            logger.debug(
                f"Pre-filtered as cloudy (ORIGFILE): "
                f"{ft.path.name} -> {origfile}"
            )

    # The probe found no corresponding assessments. Assume the remaining
    # unresolved candidates are not logged either.
    if probe_hits == 0 and rest:
        logger.warning(
            f"ORIGFILE fallback found no matches in a probe of "
            f"{len(probe)}/{len(unresolved)} unresolved candidate(s); "
            f"skipping the remaining {len(rest)} to avoid unnecessary I/O."
        )
        return [
            ft for i, ft in enumerate(file_times)
            if keep[i]
        ]

    # --- Pass 5: probe found matches; inspect the remaining candidates ----
    if rest:
        logger.debug(
            f"ORIGFILE fallback found {probe_hits}/{len(probe)} matches "
            f"in probe; attempting the remaining {len(rest)} unresolved "
            f"candidate(s)."
        )

        for i, ft in rest:
            origfile = _read_origfile_basename(ft.path)

            if origfile in cloudy_filenames:
                keep[i] = False
                logger.debug(
                    f"Pre-filtered as cloudy (ORIGFILE): "
                    f"{ft.path.name} -> {origfile}"
                )

    return [
        ft for i, ft in enumerate(file_times)
        if keep[i]
    ]


def filter_file_times_by_cloud(
        file_times: list[FileTime],
        *,
        cloud_log_path: Path | str | None,
        use_cache: bool,
        threshold: float,
        thresholds: CloudScoreThresholds | None = None,
        origfile_probe_size: int | None = DEFAULT_ORIGFILE_PROBE_SIZE,
) -> list[FileTime]:
    """
    Remove files already classified as cloudy in the assessment log.

    Files without a resolvable cloud assessment are retained.

    If cloud assessment caching is disabled, the log is unavailable,
    or the filtering worker encounters an error, the original list
    is returned unchanged.

    Parameters
    ----------
    file_times
        Candidates to filter.
    cloud_log_path
        Path to the cloud assessment log.
    use_cache
        Whether cached cloud assessments should be used.
    threshold
        Cloud-score threshold. Scores strictly above this value
        are classified as cloudy.
    thresholds
        Optional thresholds used to recalculate cloud scores from
        their logged metrics.
    origfile_probe_size
        Number of unresolved candidates to probe before deciding
        whether to apply the ORIGFILE fallback to the remaining files.
        Set to None to inspect every unresolved candidate.

    Returns
    -------
    list[FileTime]
        Candidates not classified as cloudy, preserving input order.
    """
    if not use_cache or not file_times:
        return file_times

    if origfile_probe_size is not None and origfile_probe_size <= 0:
        raise ValueError(
            f"'origfile_probe_size' must be positive or None, "
            f"got {origfile_probe_size!r}."
        )

    cloud_log_path = parse_path(cloud_log_path)

    if cloud_log_path is None or not is_file(cloud_log_path):
        return file_times

    result = _try_cloud_filtering(
        file_times,
        cloud_log_path,
        threshold=threshold,
        thresholds=thresholds,
        origfile_probe_size=origfile_probe_size,
    )

    # Fall back to the original list if the protected worker fails.
    return result if result is not None else file_times
