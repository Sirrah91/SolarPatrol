import numpy as np
import astropy.units as u
from astropy.io import fits

from src.geometry.grids import create_pixel_grid, pixel_distance_from_center
from src.solar.calculations.coordinates import pixels_to_hgs
from src.solar.models.observer import SolarObserverGeometry
from src.core.types import CalibrationArray


def compute_mu_observer(header: fits.Header) -> CalibrationArray:
    """
    Full physical μ computation using observer geometry.
    """

    observer = SolarObserverGeometry.from_header(header)
    hgs = pixels_to_hgs(header)
    sep = hgs.separation(observer.skycoord).to(u.rad)

    return np.cos(sep)


def compute_mu_approx(header: fits.Header) -> CalibrationArray:
    """
    Compute mu (cosine of heliocentric angle) using a radial approximation.

    Uses create_pixel_grid and calculate_distance_from_center from masks.geometry.
    """
    ny, nx = header["NAXIS2"], header["NAXIS1"]
    crpix1, crpix2 = header["CRPIX1"], header["CRPIX2"]

    rsun_px = header["RSUN_OBS"] / header["CDELT1"]

    # Use imported function
    xx, yy = create_pixel_grid(nx, ny, crpix1, crpix2)
    distance_sq = pixel_distance_from_center(xx, yy)

    r_over_rsun = distance_sq / rsun_px
    r_over_rsun[np.logical_or(r_over_rsun < 0.0, r_over_rsun > 1.0)] = np.nan

    return np.sqrt(1.0 - r_over_rsun ** 2)
