import numpy as np
from src.core.constants import NUM_EPS
from src.core.types import (
    RawImageArray,
    CalibrationArray
)


def dark_frame_correction(
        image: RawImageArray,
        dark_frame: CalibrationArray | None
) -> RawImageArray:
    """
    Subtract the dark frame from the fits_image (In-place operation).
    """
    if dark_frame is None:
        return image

    image -= dark_frame
    return image


def flat_field_correction(
        image: RawImageArray,
        flat_field: CalibrationArray | None
) -> RawImageArray:
    """
    Divide the fits_image by the flat field (In-place operation).
    """
    if flat_field is None:
        return image

    # Clip to avoid division by zero or floating-point overflow
    image /= np.clip(flat_field, NUM_EPS, None)
    return image
