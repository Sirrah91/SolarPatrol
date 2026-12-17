import numpy as np
from scipy.stats import binned_statistic

from src.geometry.models import CenteredImage
from src.core.logging import get_logger
from src.core.types import ImageMask, CalibrationArray, ProcessedImageArray

logger = get_logger("masks.fits_image")


def compute_radial_median(
        centered: CenteredImage[ProcessedImageArray],
        *,
        mask: ImageMask | None = None,
        radius: float | None = None,
        nbins: int | None = None,
        fill_value: float,
) -> CalibrationArray:
    """
    Circularly-symmetric background model built from radial median bins.

    For each annular bin the median intensity is computed from pixels selected
    by *mask* (typically the off-disk region).  A 1-D interpolant is then
    evaluated at every pixel, producing a 2-D model fits_image.

    Parameters
    ----------
    centered : CenteredImage
        2-D solar fits_image with centre
    radius : float or None, optional
        Disk radius in pixels.  ``None`` → uses the maximum radial distance.
    mask : ImageMask or None, optional
        Boolean mask selecting the pixels used to build the model.
        ``None`` → all pixels within *radius* are used.
    nbins : int or None, optional
        Number of radial bins.  Defaults to ``int(radius)``.
    fill_value : float, optional
        Value to fill outside the mask area.

    Returns
    -------
    CalibrationArray
        2-D array (same shape as *fits_image*) containing the radial model.
        Pixels outside the unmasked region are set to ``fill_value``.
    """
    image = centered.data
    ny, nx = image.shape
    y, x = np.ogrid[:ny, :nx]

    r = np.hypot(x - centered.col_center, y - centered.row_center)

    if radius is None:
        radius = float(np.max(r))

    if mask is None:
        mask = r <= radius

    if nbins is None:
        nbins = max(1, int(radius))

    r_vals = r[mask]
    i_vals = image[mask]

    bin_edges = np.linspace(0.0, radius, nbins + 1)
    bin_centres = 0.5 * (bin_edges[:-1] + bin_edges[1:])

    medians, _, _ = binned_statistic(
        r_vals, i_vals,
        statistic=lambda v: np.nanmedian(v),
        bins=bin_edges,
    )

    valid = np.isfinite(medians)
    if valid.any() and not valid.all():
        medians = np.interp(
            bin_centres, bin_centres[valid], medians[valid],
            left=medians[valid][0], right=medians[valid][-1],
        )

    radial_model = np.interp(
        r, bin_centres, medians,
        left=medians[0], right=medians[-1]
    )
    radial_model[~mask] = fill_value

    logger.debug("Radial-median concentric model computed.")
    return radial_model
