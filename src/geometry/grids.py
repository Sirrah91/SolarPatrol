"""Geometric Grid Utilities."""
import numpy as np

from src.core.types import CoordinateGrid


def create_pixel_grid(
        nx: int,
        ny: int,
        crpix1: float,
        crpix2: float,
) -> tuple[CoordinateGrid, CoordinateGrid]:
    """
    Create pixel coordinate grids relative to the WCS reference pixel (CRPIX).

    FITS uses 1-based indexing, so we subtract ``(crpix - 1)`` to get
    offsets centred at 0.

    Parameters
    ----------
    nx, ny : int
        Number of columns and rows.
    crpix1, crpix2 : float
        Reference pixel X and Y coordinates (1-based FITS convention).

    Returns
    -------
    xx, yy : CoordinateGrid
        Pixel offsets from the reference pixel (column and row grids).
    """
    # FITS uses 1-based indexing
    x = np.arange(nx) - (crpix1 - 1.0)
    y = np.arange(ny) - (crpix2 - 1.0)
    xx, yy = np.meshgrid(x, y, indexing="xy")
    return xx, yy


def pixel_distance_from_center(xx: CoordinateGrid, yy: CoordinateGrid) -> CoordinateGrid:
    """
    Euclidean distance from the origin for each pixel in the grid.

    Previously named ``calculate_distance_from_center``  that function
    returned *squared* distance, making the name misleading.

    Parameters
    ----------
    xx, yy : CoordinateGrid
        Pixel offset grids from :func:`create_pixel_grid`.

    Returns
    -------
    CoordinateGrid
        Distance array, same shape as *xx* / *yy*.
    """
    return np.hypot(xx, yy)
