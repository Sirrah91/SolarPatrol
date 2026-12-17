"""Sharpness Metrics."""
from typing import Callable

import numpy as np
from scipy.ndimage import gaussian_laplace

from src.core.logging import get_logger
from src.core.types import SharpnessMethod
from src.core.constants import FP
from src.core.types import RawImageArray, ImageMask

logger = get_logger("quality.sharpness")


# ---------------------------------------------------------------------------
# Method registry
#
# Keys match SharpnessMethod literals.  Add new methods here  the dispatch
# in image_sharpness() picks them up automatically.
# ---------------------------------------------------------------------------

def _laplacian_operator(image: RawImageArray, *, pixel_scale_arcsec: float = 1.0) -> RawImageArray:
    """
    Smoothes and computes the Laplacian using a physical scale metric.
    """
    # Target a fixed physical smoothing radius (e.g., 1.5 arcseconds)
    target_physical_sigma = 1.5

    # Calculate what that sigma means in terms of actual pixels
    pixel_sigma = target_physical_sigma / pixel_scale_arcsec

    # Combined Gaussian blur + Laplace normalized by the scale
    return gaussian_laplace(image, sigma=pixel_sigma) / (pixel_scale_arcsec ** 2)


_SHARPNESS_OPERATORS: dict[SharpnessMethod, Callable[[RawImageArray], RawImageArray]] = {
    "laplacian": _laplacian_operator,
    # Future:
    # "sobel": sobel_operator,
    # "brenner": brenner_operator,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def image_sharpness(
        image: RawImageArray,
        *,
        method: SharpnessMethod,
        mask: ImageMask | None = None,
        pixel_scale_arcsec: float = 1.0,
) -> float:
    """
    Compute an fits_image sharpness score using the specified edge operator.

    The score is the variance of the operator's response, restricted to
    *mask* pixels when provided.

    Parameters
    ----------
    image : RawImageArray
        Input 2-D fits_image array.
    mask : ImageMask or None, optional
        Boolean mask  ``True`` selects the region of interest (solar disk).
        The full fits_image is used when ``None``.
    method : SharpnessMethod, optional
        Edge operator to apply.  Currently ``"laplacian"`` (default).
    pixel_scale_arcsec : float , optional
        XXX

    Returns
    -------
    float
        Variance of the operator response.  ``0.0`` when no valid pixels
        are available.

    Raises
    ------
    ValueError
        If *method* is not in the registry.
    """
    operator = _SHARPNESS_OPERATORS.get(method.lower())
    if operator is None:
        raise ValueError(
            f"Unknown sharpness method: {method!r}. "
            f"Available: {available_sharpness_methods()}"
        )

    img_float = image.astype(FP)

    if mask is None:
        response = operator(img_float, pixel_scale_arcsec=pixel_scale_arcsec).ravel()
    else:
        mask_bool = mask.astype(bool)
        if not np.any(mask_bool):
            logger.warning("Mask contains no valid pixels - returning sharpness=0.0.")
            return 0.0
        response = operator(img_float, pixel_scale_arcsec=pixel_scale_arcsec)[mask_bool]

    if len(response) == 0:
        return 0.0

    score = float(np.var(response))
    logger.debug(f"Sharpness ({method}): {score:.6f}")
    return score


def available_sharpness_methods() -> list[str]:
    """Return the list of registered sharpness method names."""
    return sorted(_SHARPNESS_OPERATORS)
