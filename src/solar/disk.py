from typing import Sequence

import numpy as np

from src.core.constants import USE_FAST_ALGORITHMS_DEFAULT
from src.core.types import CalibratedImageArray
from src.core.logging import get_logger
from src.geometry.circle import compute_circle_properties
from src.geometry.models import Circle, CircleFit, SolarDisk
from src.masks.disk import photosphere_segmentation_mask

logger = get_logger("solar.disk")


def locate_solar_disk(
        image: CalibratedImageArray,
        *,
        pixel_scale_arcsec: float,
        otsu_factor: float,
        otsu_factors_for_center: Sequence[float] | None = None,
        use_fast_algorithms: bool = USE_FAST_ALGORITHMS_DEFAULT,
) -> SolarDisk[CalibratedImageArray]:
    """
    Segment the solar photosphere and fit a geometric circle.

    Parameters
    ----------
    otsu_factor : float
        The segmentation actually used downstream. Its fit always supplies
        the returned circle's radius, since the radius genuinely does vary
        with the segmentation threshold and should match the mask actually
        used downstream.
    otsu_factors_for_center : Sequence[float], optional
        If given, the disk is additionally segmented and fit once per factor
        in this sequence (plus `otsu_factor` itself), and the returned
        circle's center is the median across all of them. Unlike the radius,
        the fitted center is essentially otsu-independent within the stable
        threshold plateau (empirically ~0.8-1.1; degrades outside it, and
        collapses entirely on poor-seeing/coma frames), so stabilizing it
        this way filters out per-fit noise. When omitted, the center is
        simply whatever `otsu_factor` produced.

    Returns
    -------
    SolarDisk
        Couples the original fits_image with its fitted geometry.
    """
    fit_result = _locate_disk_center_stabilized(
        image,
        pixel_scale_arcsec=pixel_scale_arcsec,
        reference_otsu_factor=otsu_factor,
        otsu_factors=otsu_factors_for_center,
        use_fast_algorithms=use_fast_algorithms,
    )

    return SolarDisk(data=image, fit=fit_result)


def _locate_disk_center_stabilized(
        image: CalibratedImageArray,
        *,
        pixel_scale_arcsec: float,
        reference_otsu_factor: float,
        otsu_factors: Sequence[float] | None,
        use_fast_algorithms: bool,
) -> CircleFit:
    """
    Fit the circle once per Otsu factor and combine the results: the center
    is the median across all factors' fits (including the reference one),
    the radius comes straight from `reference_otsu_factor`'s own fit. With
    `otsu_factors=None` this degenerates to a single ordinary fit at
    `reference_otsu_factor`.
    """
    all_factors = (
        {reference_otsu_factor, *otsu_factors}
        if otsu_factors is not None
        else {reference_otsu_factor}
    )
    fits = {
        factor: compute_circle_properties(
            binary_image=photosphere_segmentation_mask(image, otsu_factor=factor),
            pixel_scale_arcsec=pixel_scale_arcsec,
            use_fast_algorithms=use_fast_algorithms,
        )
        for factor in all_factors
    }

    reference_fit = fits[reference_otsu_factor]
    row_centers = [fit.row_center for fit in fits.values()]
    col_centers = [fit.col_center for fit in fits.values()]
    median_row_center = float(np.median(row_centers))
    median_col_center = float(np.median(col_centers))
    is_stabilized = len(all_factors) > 1

    # Diagnostic: on a well-behaved frame the center should barely move across
    # factors (fit noise only). A large spread means the factor set has left
    # the stable threshold plateau -- e.g. a coma-contaminated edge, where the
    # center trends with otsu_factor instead of clustering -- and the median
    # above is masking a systematic bias rather than averaging out noise.
    spread_row_px = max(row_centers) - min(row_centers)
    spread_col_px = max(col_centers) - min(col_centers)
    spread_row_arcsec = spread_row_px * pixel_scale_arcsec
    spread_col_arcsec = spread_col_px * pixel_scale_arcsec

    logger.debug(
        "Center-stabilized fit: center median over %d factors = (%.2f, %.2f) px "
        "(reference alone: (%.2f, %.2f) px), spread row=%.2f arcsec (%.2f px) "
        "col=%.2f arcsec (%.2f px), radius from otsu_factor=%.3f (%s) = %.2f px",
        len(all_factors), median_row_center, median_col_center,
        reference_fit.row_center, reference_fit.col_center,
        spread_row_arcsec, spread_row_px, spread_col_arcsec, spread_col_px,
        reference_otsu_factor, reference_fit.method, reference_fit.radius,
    )

    return CircleFit(
        circle=Circle(
            row_center=median_row_center,
            col_center=median_col_center,
            radius=reference_fit.radius,
        ),
        method=f"{reference_fit.method}+center_median" if is_stabilized else reference_fit.method,
    )
