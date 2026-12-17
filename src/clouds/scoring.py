"""Cloud Scoring Logic."""
from src.core.logging import get_logger
from src.clouds.models import CloudMetrics, CloudScoreThresholds

logger = get_logger("clouds.scoring")


def evaluate_cloud_score(
        metrics: CloudMetrics,
        thresholds: CloudScoreThresholds
) -> float:
    """
    Calculate a composite cloud score based on fits_image metrics.

    The score ranges from 0.0 (Clear Sun) to >3.0 (No Sun detected or severe issues).
    Higher scores indicate more cloudy or poor-quality conditions.

    Scoring Logic:
    - **Base Offset**: Determined by the classification category:
      - 0.0: Clear Sun (all strict criteria met)
      - 1.0: Weak clouds (loose uniformity met, others fail)
      - 2.0: Strong clouds (coverage fails or uniformity fails completely)
      - 3.0: No Sun visible
    - **Penalty**: Added to the base offset, calculated as the sum of normalized
      deviations for contrast, coverage, and both strict/loose uniformity bounds.

    Parameters
    ----------
    metrics : CloudMetrics
        Object containing sun_visible, contrast_ratio, disk_coverage, and disk_uniformity.
    thresholds : CloudScoreThresholds
        Thresholds to use for classification.

    Returns
    -------
    float
        The calculated cloud score.
    """
    # Check bounds
    contrast_ok = metrics.contrast_ratio in thresholds.contrast_bounds
    coverage_ok = (
            metrics.disk_coverage in thresholds.coverage_bounds
            and metrics.contrast_ratio > thresholds.min_contrast
    )
    uniformity_strict_ok = metrics.disk_uniformity in thresholds.uniformity_bounds_strict
    uniformity_loose_ok = metrics.disk_uniformity in thresholds.uniformity_bounds_loose

    # Calculate penalty based on deviation from ideal bounds
    penalty = (
            thresholds.contrast_bounds.distance(metrics.contrast_ratio)
            + thresholds.coverage_bounds.distance(metrics.disk_coverage)
            + thresholds.uniformity_bounds_strict.distance(metrics.disk_uniformity)
            + thresholds.uniformity_bounds_loose.distance(metrics.disk_uniformity)
    )

    # Determine base offset and log classification
    if not metrics.sun_visible:
        offset = 5.0
        logger.debug("Classified as: No Sun")

    elif (
            contrast_ok
            and coverage_ok
            and uniformity_strict_ok
    ):
        offset = 0.0
        logger.debug("Classified as: Clear Sun")

    elif (
            coverage_ok
            and uniformity_loose_ok
            and not uniformity_strict_ok
    ):
        offset = 1.0
        logger.debug("Classified as: Weak clouds (Uniformity)")

    elif (
            coverage_ok
            and uniformity_strict_ok
            and not contrast_ok
    ):
        offset = 1.0
        logger.debug("Classified as: Weak clouds (Contrast)")

    elif not coverage_ok:
        offset = 2.0
        logger.debug("Classified as: Strong clouds (Coverage)")

    elif coverage_ok and not uniformity_loose_ok:
        offset = 2.0
        logger.debug("Classified as: Strong clouds (Uniformity)")

    else:
        raise RuntimeError(
            "Unhandled cloud classification state. "
            "This indicates an inconsistency in the classification logic."
        )

    return offset + penalty
