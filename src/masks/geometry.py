"""Geometric Mask Utilities."""
import numpy as np
from scipy.ndimage import binary_erosion, generate_binary_structure

from src.core.types import CoordinateTuple, ImageMask


def circular_mask(
        shape: tuple[int, int],
        *,
        center: CoordinateTuple | None = None,
        radius: float | None = None
) -> ImageMask:
    """
    Generate a binary circular mask with True values inside the circle.

    Parameters
    ----------
    shape : tuple[int, int]
        Shape of the output array (height, width).
    center : CoordinateTuple | None
        Center coordinates (cy, cx). If None, defaults to fits_image center.
    radius : float | None
        Radius in pixels. If None, defaults to the largest radius fitting
        inside the fits_image from the given center.

    Returns
    -------
    ImageMask
        Boolean array where pixels inside the circle are True.
    """
    h, w = shape
    if center is None:
        cy, cx = h / 2.0, w / 2.0
    else:
        cy, cx = center

    if radius is None:
        # Calculate max possible radius to fit within bounds
        radius = min(cx, w - cx, cy, h - cy)

    y, x = np.ogrid[:h, :w]
    distance = (y - cy) ** 2 + (x - cx) ** 2
    return distance <= radius ** 2


def contour_mask(mask: ImageMask) -> ImageMask:
    """
    Extract the boundary (edges) of a binary mask.

    Parameters
    ----------
    mask : ImageMask
        Binary input mask.

    Returns
    -------
    ImageMask
        Binary mask where only the edge pixels are True.
    """
    structure = generate_binary_structure(2, 1)
    eroded = binary_erosion(mask, structure=structure)
    # XOR returns True where masks differ (i.e., the boundary)
    return mask ^ eroded
