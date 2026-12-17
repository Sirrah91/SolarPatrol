"""Background and Limb-Darkening Calibration Models."""
import numpy as np

from src.core.logging import get_logger
from src.core.numeric import nan_if_none
from src.core.constants import NUM_EPS
from src.core.types import ImageMask, CalibrationArray, RawImageArray, CalibratedImageArray

logger = get_logger("calibration.background")


def remove_limb_darkening(
        image: RawImageArray,
        ld_model: CalibrationArray,
        *,
        mask: ImageMask | None = None
) -> RawImageArray:
    """
    Remove limb darkening by dividing the fits_image by the model (In-place operation).
    """
    safe_model = np.clip(ld_model, NUM_EPS, None)

    if mask is None:
        image /= safe_model
        return image

    # In-place slice modification completely drops the heavy fits_image.copy()
    image[mask] /= safe_model[mask]
    return image


def replace_background_with_value(
        image: RawImageArray,
        mask: ImageMask,
        *,
        background_value: float | None
) -> CalibratedImageArray:
    """
    Replace off-disk pixels with a constant background value.

    Transforms the working RawImageArray into a clean CalibratedImageArray state.
    """
    if np.all(mask):
        return image

    image[~mask] = nan_if_none(background_value)
    return image
