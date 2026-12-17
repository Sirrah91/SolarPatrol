"""Representative image selection.

Splits an observation interval into equal-duration (or equal-count)
segments and picks the image closest to the temporal centre of each.

Input candidates are expected to have already undergone time and cloud
filtering.
"""

from src.core.logging import get_logger
from src.grouping.models import FileTime
from src.grouping.buckets import compute_buckets, BucketStrategy

logger = get_logger("grouping.representative_images")


def select_representative_images(
        file_times: list[FileTime],
        *,
        parts: int,
        strategy: BucketStrategy = BucketStrategy.TIME,
) -> list[FileTime]:
    """
    Split the observation interval into ``parts`` segments and select
    the temporally most representative image from each.

    Candidates are expected to have valid observation times and to have
    already undergone any required filtering.

    Ties are broken by choosing the first candidate in the input order.

    This function never raises for missing or empty input. It returns
    an empty list or a shorter-than-requested list if fewer candidates
    than requested are available.

    Parameters
    ----------
    file_times
        Time-filtered and, if required, cloud-filtered candidates.
    parts
        Number of segments.
    strategy
        Bucket selection strategy.

    Returns
    -------
    list[FileTime]
        Up to ``min(parts, len(file_times))`` representative images,
        ordered chronologically by segment.
    """
    if parts <= 0:
        raise ValueError(f"'parts' must be positive, got {parts!r}.")

    if not file_times:
        logger.warning("No eligible file times provided; nothing to select.")
        return []

    if len(file_times) < parts:
        logger.warning(
            f"Only {len(file_times)} candidate(s) available for "
            f"{parts} requested parts; returning {len(file_times)}."
        )

    parts = min(parts, len(file_times))

    t_min = min(ft.time_unix for ft in file_times)
    t_max = max(ft.time_unix for ft in file_times)
    segment = (t_max - t_min) / parts if t_max > t_min else 0.0

    buckets = compute_buckets(file_times, parts, strategy=strategy)

    selected: list[FileTime] = []

    for i, candidates in enumerate(buckets):
        center = t_min + (i + 0.5) * segment

        best = min(
            candidates,
            key=lambda ft: abs(ft.time_unix - center),
        )

        distance = abs(best.time_unix - center)

        logger.debug(
            f"Selected image: {best}, distance from segment center: {distance}"
        )

        selected.append(best)

    return selected
