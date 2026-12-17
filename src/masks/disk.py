"""Solar Disk Masking."""
import numpy as np
from skimage.filters import threshold_otsu

from src.geometry.models import SolarDisk, CenteredImage
from src.masks.image import compute_radial_median
from src.core.image import compute_peak_intensity
from src.core.logging import get_logger
from src.core.types import AnySolarArray, ImageMask, CalibratedImageArray

logger = get_logger("masks.disk")


def photosphere_segmentation_mask(
        image: AnySolarArray,
        *,
        otsu_factor: float,
) -> ImageMask:
    """Isolates the bright solar photosphere core using Otsu's method (ignores faint prominences)."""
    finite_vals = image[np.isfinite(image)]
    if finite_vals.size == 0:
        raise ValueError("No finite values found in the fits_image.")
    return image > (threshold_otsu(finite_vals) * otsu_factor)


def prominence_inclusive_mask(
        image: AnySolarArray,
        *,
        max_factor: float
) -> ImageMask:
    """Isolates the entire solar structure including faint off-limb prominences against deep space."""
    return image > (compute_peak_intensity(image) * max_factor)


def solar_foreground_mask(
        solar_disk: SolarDisk[CalibratedImageArray],
        *,
        prominence_threshold: float,
) -> ImageMask:
    """
    Estimate the complete solar foreground (disk + prominences)
    using a radial-median background model.
    """
    image = solar_disk.data
    fit = solar_disk.fit

    disk_mask = solar_disk.circular_mask()

    centered = CenteredImage(
        data=image,
        row_center=fit.row_center,
        col_center=fit.col_center,
    )

    background = compute_radial_median(
        centered,
        mask=~disk_mask,
        fill_value=np.nan,
    )

    prominence_mask = (image - background) >= prominence_threshold

    return disk_mask | prominence_mask
