"""Wavelength registry."""
from functools import lru_cache
from typing import TypeAlias, Literal

import astropy.units as u
from astropy.coordinates import SpectralCoord

from src.clouds.models import CloudScoreThresholds
from src.core.types import Bounds
from src.solar.models.wavelength import Wavelength

_BUILDERS = {
    "h_alpha": lambda: Wavelength(
        name="H-alpha",
        wavelength=SpectralCoord(6562.81 * u.angstrom),
        limb_darkening_coefficients=(0.28202, 2.12303, -5.18360, 8.77765, -7.37497, 2.37588),
        default_cloud_thresholds=CloudScoreThresholds(
            min_contrast=40.0,
            contrast_bounds=Bounds(lo=52.0, hi=float("inf")),
            coverage_bounds=Bounds(lo=0.95, hi=1.05),
            uniformity_bounds_strict=Bounds(lo=0.152, hi=0.160),
            uniformity_bounds_loose=Bounds(lo=0.142, hi=0.170),
        ),
    ),
    "white_light": lambda: Wavelength(
        name="White light",
        wavelength=SpectralCoord(5360.00 * u.angstrom),
        limb_darkening_coefficients=(0.26814, 1.03956, -0.19097, -0.71724, 0.98599, -0.38547),
        default_cloud_thresholds=CloudScoreThresholds(
            min_contrast=15.0,
            contrast_bounds=Bounds(lo=20.0, hi=float("inf")),
            coverage_bounds=Bounds(lo=0.95, hi=1.05),
            uniformity_bounds_strict=Bounds(lo=0.199, hi=0.203),
            uniformity_bounds_loose=Bounds(lo=0.180, hi=0.220),
        ),
    ),
}

WavelengthKey: TypeAlias = Literal[*_BUILDERS.keys()]


@lru_cache(maxsize=None)
def get_wavelength(key: WavelengthKey) -> Wavelength:
    """
    Return wavelength by registry key, constructing it lazily on first
    request. Result is cached, so repeated calls for the same key return
    the same object without rebuilding.
    """
    try:
        return _BUILDERS[key.lower()]()
    except KeyError:
        available = ", ".join(sorted(_BUILDERS))
        raise ValueError(
            f"Unknown wavelength '{key}'. Available wavelengths: {available}."
        )
