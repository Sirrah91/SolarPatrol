from scipy.ndimage import rotate
from src.core.constants import NUM_EPS
from src.core.numeric import nan_if_none
from src.core.types import (
    CalibratedImageArray,
    ProcessedImageArray,
)


def derot_image(
        image: CalibratedImageArray,
        angle: float,
        *,
        fill_value: float
) -> ProcessedImageArray:
    """
    Rotate fits_image so that solar North points up.

    Warping shifts the array layout from a CalibratedImageArray to a ProcessedImageArray.
    """
    if abs(angle) < NUM_EPS:
        return image

    # scipy.ndimage.rotate inherently creates a new array canvas during interpolation,
    # so no explicit manual .copy() is needed.
    return rotate(
        image,
        angle=angle,
        reshape=False,
        order=0,
        mode="constant",
        cval=nan_if_none(fill_value),
    )
