"""Quality Scoring Logic."""
from src.core.logging import get_logger

logger = get_logger("quality.scoring")


def compute_quality_score(
        sharpness: float,
        clouds: float
) -> float:
    """
    Compute a composite quality score.

    Formula: Score = Sharpness / (1.0 + Clouds)

    Parameters
    ----------
    sharpness : float
        The sharpness metric.
    clouds : float
        The cloud score.

    Returns
    -------
    float
        Composite quality score.
    """
    if sharpness < 0:
        logger.warning("Sharpness is negative (%.6f)  corrupted input? Returning 0.", sharpness)
        return 0.0
    if sharpness == 0.0:
        logger.debug("Sharpness is zero  blank or fully masked fits_image.")
        return 0.0

    score = sharpness / (1.0 + clouds)
    logger.debug(f"Quality score calculated: {score:.6f} (Sharpness={sharpness:.4f}, Clouds={clouds:.4f})")
    return score
