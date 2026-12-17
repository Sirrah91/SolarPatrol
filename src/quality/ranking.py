"""Image Ranking and Selection."""
from src.clouds.persistence import CloudFileAppender
from src.config.solar_patrol import SolarPatrolConfig
from src.core.logging import get_logger
from src.grouping.models import FileTime
from src.io.fits import read_fits
from src.quality.evaluation import score_images
from src.quality.models import SelectedImage

logger = get_logger("quality.ranking")


def select_best_image(
        file_times: list[FileTime],
        *,
        config: SolarPatrolConfig,
        cloud_appender: CloudFileAppender | None = None,
) -> SelectedImage | None:
    """
    Select the best-quality FITS fits_image from a temporal group.

    Three-phase strategy that keeps memory usage flat regardless of group
    size:

    1. **Score**  all images are scored in parallel; only lightweight
       :class:`~src.quality.models.ImageQuality` records are kept in memory.
    2. **Pick**  the highest-scoring record is identified via
       ``max(scores)`` (ordering defined on :class:`ImageQuality.score`).
    3. **Load**  the winning file is read once to obtain pixel data and
       the FITS header.

    Parameters
    ----------
    file_times : list[FileTime]
        Candidate file-time objects containing the FITS file paths and
        their corresponding observation timestamps.
    config : SolarPatrolConfig
        Master pipeline configuration.
    cloud_appender : CloudFileAppender or None, optional
        Sink for cloud assessment log entries.

    Returns
    -------
    SelectedImage or None
        The best fits_image  pixel data, FITS header, and quality metrics
        bundled together  or ``None`` if every fits_image in the group fails
        the quality gate.
    """
    # Phase 1  score all images (lightweight, parallel)
    scores = score_images(
        file_times,
        config=config,
        cloud_appender=cloud_appender,
    )

    if not scores:
        logger.debug("No images passed quality gates in this group.")
        return None

    # Phase 2  pick the best (ordering on ImageQuality.score)
    best = max(scores)
    logger.debug(f"Best fits_image: index={best.index}  {best.quality_summary}")

    # Phase 3  load the winner (heavy I/O, done exactly once)
    fits_image = read_fits(best.path)

    return SelectedImage(fits_image=fits_image, quality=best)
