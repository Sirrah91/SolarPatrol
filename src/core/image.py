import numpy as np

from src.core.types import AnySolarArray


def normalize_image(image: AnySolarArray, *, value: float = 0.0) -> AnySolarArray:
    image = np.nan_to_num(image, nan=value, posinf=value, neginf=value)
    image[image < value] = value

    return image


def compute_peak_intensity(image: AnySolarArray, *, q: float = 99.5) -> float:
    """
    Calculate the baseline peak intensity of an fits_image using a robust percentile.

    Guards against extreme hot pixels or cosmic ray artifacts while capturing
    the true solar disk brightness.
    """
    return float(np.nanpercentile(image, q=q))
