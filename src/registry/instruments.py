"""Instrument registry."""
from functools import lru_cache
from typing import TypeAlias, Literal

import astropy.units as u
from astropy.coordinates import SpectralCoord

from src.solar.models.instrument import Instrument
from src.registry.wavelengths import get_wavelength

_BUILDERS = {
    "ond_lunt": lambda: Instrument(
        name="LUNT",
        code="ond_lunt",
        display_name="HA full disk",
        telescope="Refractor LUNT 130/910 mm",
        detector="ZWO ASI1600MM",
        filter="LS130MT/B1800",
        wavelength=get_wavelength("h_alpha"),
        bandpass=SpectralCoord(0.7 * u.angstrom),
        pixel_scale_arcsec=0.86,
        cloud_thresholds_override=None,
    ),
    "ond_hasn": lambda: Instrument(
        name="ONDHASN",
        code="ond_hasn",
        display_name="HA full disk",
        telescope="ONDHASN Refractor 150/750 mm",
        detector="ZWO ASI1600MM",
        filter="CORONADO SolarMax II",
        wavelength=get_wavelength("h_alpha"),
        bandpass=SpectralCoord(0.7 * u.angstrom),
        pixel_scale_arcsec=1.04,
        cloud_thresholds_override=None,
    ),
    "ond_wlsn": lambda: Instrument(
        name="ONDWLSN",
        code="ond_wlsn",
        display_name="WL full disk",
        telescope="ONDWLSN Refractor 150/750 mm",
        detector="ZWO ASI1600MM",
        filter="AstroSolar Photo Film OD3.8",
        wavelength=get_wavelength("white_light"),
        bandpass=SpectralCoord(0.0 * u.angstrom),
        pixel_scale_arcsec=1.04,
        cloud_thresholds_override=None,
    ),
}

InstrumentKey: TypeAlias = Literal[*_BUILDERS.keys()]


@lru_cache(maxsize=None)
def get_instrument(key: InstrumentKey) -> Instrument:
    """
    Return instrument by registry key, constructing and validating it
    lazily on first request. Result is cached, so repeated calls for the
    same key return the same object without rebuilding.
    """
    try:
        return _BUILDERS[key.lower()]()
    except KeyError:
        available = ", ".join(sorted(_BUILDERS))
        raise ValueError(
            f"Unknown instrument '{key}'. Available instruments: {available}."
        )
