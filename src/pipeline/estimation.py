from datetime import datetime, timedelta, timezone

from src.core.logging import get_logger
from src.core.strings import plural
from src.pipeline.timing import PipelineTimer

logger = get_logger("pipeline.estimation")


# These are the per-group stages in process_single_group().
# "preview fits_image" is the outer preview stage; don't add any nested
# preview stages as that would count the same time twice.
_GROUP_STAGES = (
    "photometric",
    "background",
    "centering",
    "rotation",
    "metadata",
    "limb_darkening",
    "preview fits_image",
    "fits saving",
)


def estimate_image_processing_time(
        *,
        total_files: int,
        total_groups: int,
        timer: PipelineTimer | None,
) -> float | None:
    """
    Estimate remaining processing time from observed timer measurements.

    Ranking time is averaged per file. The other listed stages are averaged
    per group. Returns None until both measurements are available.
    """
    if timer is None:
        logger.info("Estimated remaining processing time: unavailable yet.")
        return None

    ranking_calls = timer.calls.get("ranking", 0)
    group_calls = timer.calls.get("photometric", 0)

    if ranking_calls <= 0 or group_calls <= 0:
        logger.info("Estimated remaining processing time: unavailable yet.")
        return None

    ranking_time = timer.times.get("ranking", 0.0)
    group_stage_time = sum(
        timer.times.get(stage, 0.0)
        for stage in _GROUP_STAGES
    )

    mean_ranking_per_file = ranking_time / ranking_calls
    mean_processing_per_group = group_stage_time / group_calls

    estimated_seconds = (
        max(0, total_files) * mean_ranking_per_file
        + max(0, total_groups) * mean_processing_per_group
    )

    remaining = max(0, round(estimated_seconds))
    hours, remainder = divmod(remaining, 3600)
    minutes, seconds = divmod(remainder, 60)

    eta_local = (
            datetime.now(timezone.utc)
            + timedelta(seconds=estimated_seconds)
    ).astimezone()

    logger.info(
        "Estimated completion: "
        f"{eta_local:%Y-%m-%d %H:%M:%S} "
        f"({plural(hours, 'hour')}, "
        f"{plural(minutes, 'minute')}, "
        f"{plural(seconds, 'second')})"
    )

    return estimated_seconds
