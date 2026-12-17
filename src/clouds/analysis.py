"""Cloud Metric Analysis."""
import numpy as np
from scipy.ndimage import uniform_filter

from src.clouds.models import CloudMetrics, CloudAnalysis, CloudScoreThresholds
from src.clouds.scoring import evaluate_cloud_score
from src.core.constants import NUM_EPS
from src.core.image import compute_peak_intensity
from src.core.logging import get_logger
from src.core.types import RawImageArray, ImageMask
from src.masks.disk import prominence_inclusive_mask

logger = get_logger("clouds.analysis")


def compute_cloud_metrics(
        image: RawImageArray,
        *,
        pixel_scale_arcsec: float,
        theoretical_solar_radius_arcsec: float,
        max_factor: float,
        max_dark_threshold: float,
        mask: ImageMask | None = None,
) -> CloudMetrics:
    """
    Compute raw cloud detection metrics for a solar fits_image.
    """
    if mask is None:
        mask = prominence_inclusive_mask(image, max_factor=max_factor)
    max_val = compute_peak_intensity(image)

    # Criterion 0: Global Visibility Verification
    sun_visible = max_val >= max_dark_threshold
    if not sun_visible:
        logger.debug(
            "Sun not visible: max intensity (%.1f}) <= threshold (%.1f)",
            max_val,
            max_dark_threshold
        )
        return CloudMetrics(
            sun_visible=False,
            contrast_ratio=np.nan,
            disk_coverage=np.nan,
            disk_uniformity=np.nan,
        )

    offdisk_mask = ~mask

    theoretical_solar_radius_px = theoretical_solar_radius_arcsec / pixel_scale_arcsec

    # Criterion 1: True Disk-to-Background Contrast Ratio (Sky Subtraction Baseline)
    mean_disk = float(np.mean(image[mask])) if np.any(mask) else np.nan
    mean_out = float(np.mean(image[offdisk_mask])) if np.any(offdisk_mask) else 0.0
    contrast_ratio = mean_disk / max(mean_out, NUM_EPS)

    # Criterion 2: Disk Coverage via Ephemeris Pixel Radius
    theoretical_disk_area = np.pi * (theoretical_solar_radius_px ** 2)
    actual_disk_pixels = float(np.sum(mask))
    disk_coverage = actual_disk_pixels / max(theoretical_disk_area, NUM_EPS)

    # Criterion 3: Disk Uniformity via Low-Pass Filter
    if np.any(mask):
        SMOOTH_SCALE_ARCSEC = 30.0
        smooth_box = max(
            1,
            round(SMOOTH_SCALE_ARCSEC / pixel_scale_arcsec),
        )
        smoothed_image = uniform_filter(image.astype(float), size=smooth_box)

        disk_smoothed_vals = smoothed_image[mask]
        mean_val = float(np.mean(disk_smoothed_vals))
        std_val = float(np.std(disk_smoothed_vals))
        disk_uniformity = std_val / mean_val if mean_val > 0.0 else np.nan
    else:
        disk_uniformity = np.nan

    return CloudMetrics(
        sun_visible=True,
        contrast_ratio=contrast_ratio,
        disk_coverage=disk_coverage,
        disk_uniformity=disk_uniformity,
    )


def analyse_cloud_image(
        image: RawImageArray,
        *,
        pixel_scale_arcsec: float,
        theoretical_solar_radius_arcsec: float,
        thresholds: CloudScoreThresholds,
        max_factor: float,
        max_dark_threshold: float,
        mask: ImageMask | None = None,
) -> CloudAnalysis:
    """
    Full cloud analysis: compute metrics then derive a composite score.

    Parameters
    ----------
    image : RawImageArray
        Input 2-D fits_image array.
    pixel_scale_arcsec : float
        pixel --> arcsecond conversion factor
    theoretical_solar_radius_arcsec : float
        The theoretical apparent radius of the solar disk in arcseconds.
    thresholds : CloudScoreThresholds
        Scoring boundaries.
    max_factor : float
        Scaling factor for automatic mask generation.
    max_dark_threshold : float
        Factor to check there is enough contrast on the image.
    mask : ImageMask or None, optional
        Pre-computed solar disk mask.

    Returns
    -------
    CloudAnalysis
        ``.score`` is ``math.inf`` for images with invalid metrics (NaN
        values), ensuring they are always rejected during selection.
        Check ``.is_valid`` before trusting the numeric score.
    """
    metrics = compute_cloud_metrics(
        image,
        pixel_scale_arcsec=pixel_scale_arcsec,
        theoretical_solar_radius_arcsec=theoretical_solar_radius_arcsec,
        max_factor=max_factor,
        max_dark_threshold=max_dark_threshold,
        mask=mask,
    )

    if not metrics.is_valid:
        logger.debug("Invalid metrics - assigning score=inf.")
        return CloudAnalysis(score=float("inf"), metrics=metrics)

    score = evaluate_cloud_score(metrics=metrics, thresholds=thresholds)
    return CloudAnalysis(score=score, metrics=metrics)
