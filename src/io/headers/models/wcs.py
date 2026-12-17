"""
Solar FITS/WCS representation layer.

Translates already-resolved physical quantities into FITS-compatible WCS
keywords. No physics here: only deterministic mapping.

Inputs
  geometry   needs crpix1, crpix2, crval1, crval2, cdelt1, cdelt2
             (see ImageGeometry additions below; per-axis scale)
  ephemeris  SolarEphemeris: l0, b0, p_angle, radius, rotation_angle,
             carrington_rotation
  observer   SolarObserverGeometry: crln_obs, crlt_obs, hgln_obs, hglt_obs,
             dsun_obs, rsun_obs
  geometry may also carry radius_px (measured disk-fit radius) -> SOLAR_R.

  Every input is optional; a builder only runs for the inputs it has.

Overlap with other models is intended (see base.py): first writer wins.
CROTA2 and the PC matrix are WCS keywords and live here.
"""
import numpy as np
import astropy.units as u
from astropy.coordinates import Angle
from astropy.io import fits

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.geometry.models import ImageGeometry
from src.io.headers.utils import safe_round
from src.solar.constants import DSUN_REF, RSUN_REF
from src.solar.models.ephemeris import SolarEphemeris
from src.solar.models.observer import SolarObserverGeometry

from src.io.headers.models.base import HeaderWriter


@dataclass_model
class SolarWCS(HeaderWriter, Serializable):
    """
    FITS/WCS representation of a solar observation.

    This class is responsible ONLY for translating physical quantities
    into FITS keywords and WCS conventions.
    """
    geometry: ImageGeometry | None = None
    ephemeris: SolarEphemeris | None = None
    observer: SolarObserverGeometry | None = None

    derotated: bool = False
    overwrite: bool = False          # this instance's default for _put; a per-call overwrite= wins

    # ------------------------------------------------------------
    # WCS keywords
    # ------------------------------------------------------------

    def write_coordinate_system(self, header: fits.Header) -> None:
        self._put(header, "WCSAXES", 2, "Number of WCS axes")
        self._put(header, "WCSNAME", "Helioprojective-Cartesian", "WCS coordinate system")

        self._put(header, "CTYPE1", "HPLN-TAN", "Helioprojective longitude")
        self._put(header, "CTYPE2", "HPLT-TAN", "Helioprojective latitude")

        self._put(header, "CUNIT1", "arcsec", "Units of CRVAL1 and CDELT1")
        self._put(header, "CUNIT2", "arcsec", "Units of CRVAL2 and CDELT2")

        self._put(header, "CNAME1", "Helioprojective longitude", "Name of coordinate axis 1")
        self._put(header, "CNAME2", "Helioprojective latitude", "Name of coordinate axis 2")

    def write_geometry(self, header: fits.Header) -> None:
        g = self.geometry
        self._put(header, "CRPIX1", safe_round(g.crpix1), "[px] Reference pixel coordinate of axis 1")
        self._put(header, "CRPIX2", safe_round(g.crpix2), "[px] Reference pixel coordinate of axis 2")

        self._put(header, "CRVAL1", safe_round(g.crval1), "[arcsec] Coordinate at CRPIX1")
        self._put(header, "CRVAL2", safe_round(g.crval2), "[arcsec] Coordinate at CRPIX2")

        self._put(header, "CDELT1", safe_round(g.cdelt1), "[arcsec/px] Image scale of axis 1")
        self._put(header, "CDELT2", safe_round(g.cdelt2), "[arcsec/px] Image scale of axis 2")

        self._put(header, "SOLAR_R", safe_round(g.radius_px), "[px] Radius of the fitted solar disk")

    def _rotation_angle(self, header: fits.Header) -> Angle:
        if self.derotated:
            return Angle(0.0 * u.deg)
        existing = self._first(header, "CROTA2")
        if existing is not None and not self.overwrite:
            # keep CROTA2 and the PC matrix describing the same rotation
            return Angle(float(existing) * u.deg)
        return self.ephemeris.rotation_angle

    def _cdelt_ratio(self, header: fits.Header) -> float | None:
        """lambda = CDELT2 / CDELT1 (WCS Paper II), from geometry or the header; None if unknown."""
        if self.geometry is not None:
            cdelt1, cdelt2 = self.geometry.cdelt1, self.geometry.cdelt2
        else:
            cdelt1, cdelt2 = self._first(header, "CDELT1"), self._first(header, "CDELT2")
        if cdelt1 is None or cdelt2 is None:
            return None
        return float(cdelt2) / float(cdelt1)

    def write_rotation(self, header: fits.Header) -> None:
        angle = self._rotation_angle(header)
        force = self.derotated            # data rotated now: a stale header angle must not survive

        self._put(header, "CROTA2", safe_round(angle.deg), "[deg] Rotation angle", overwrite=force or None)

        lam = self._cdelt_ratio(header)
        if lam is None:                   # no scale known -> no PC matrix rather than an assumed one
            return
        cos_a, sin_a = np.cos(angle.rad), np.sin(angle.rad)
        self._put(header, "PC1_1", safe_round(cos_a), "cos(angle)", overwrite=force or None)
        self._put(header, "PC1_2", safe_round(-lam * sin_a), "-lambda*sin(angle)", overwrite=force or None)
        self._put(header, "PC2_1", safe_round(sin_a / lam), "sin(angle)/lambda", overwrite=force or None)
        self._put(header, "PC2_2", safe_round(cos_a), "cos(angle)", overwrite=force or None)

    def write_ephemeris(self, header: fits.Header) -> None:
        e = self.ephemeris
        self._put(header, "SOLAR_L0", safe_round(e.l0.deg), "[deg] Solar L0 angle")
        self._put(header, "SOLAR_B0", safe_round(e.b0.deg), "[deg] Solar B0 angle")
        self._put(header, "SOLAR_P0", safe_round(e.p_angle.deg), "[deg] Solar P angle")
        if self.observer is None:
            # no observer position: Earth-centred ephemeris radius (write_observer owns RSUN_OBS otherwise)
            self._put(header, "RSUN_OBS", safe_round(e.radius.arcsec), "[arcsec] Apparent solar radius (Earth centre)")
        self._put(header, "CAR_ROT", e.carrington_rotation, "Carrington rotation number")

    def write_observer(self, header: fits.Header) -> None:
        o = self.observer
        self._put(header, "CRLN_OBS", safe_round(o.crln_obs.deg), "[deg] Carrington longitude of observer")
        self._put(header, "CRLT_OBS", safe_round(o.crlt_obs.deg), "[deg] Carrington latitude of observer")
        self._put(header, "HGLN_OBS", safe_round(o.hgln_obs.deg), "[deg] Stonyhurst heliographic longitude")
        self._put(header, "HGLT_OBS", safe_round(o.hglt_obs.deg), "[deg] Stonyhurst heliographic latitude")
        self._put(header, "DSUN_OBS", safe_round(o.dsun_obs.m), "[m] Distance from observer to Sun center")
        self._put(header, "RSUN_OBS", safe_round(o.rsun_obs.arcsec), "[arcsec] Apparent solar radius (RSUN_REF at DSUN_OBS)")

    def write_reference_constants(self, header: fits.Header) -> None:
        self._put(header, "RSUN_REF", safe_round(RSUN_REF.m), "[m] Reference solar radius")
        self._put(header, "DSUN_REF", safe_round(DSUN_REF.m), "[m] Reference Sun-Earth distance")

    # ------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------

    def apply(self, header: fits.Header) -> fits.Header:
        """Apply the full SolarWCS transformation to a FITS header."""
        self.write_coordinate_system(header)
        if self.geometry is not None:
            self.write_geometry(header)
        if self.ephemeris is not None:
            self.write_rotation(header)
            self.write_ephemeris(header)
        if self.observer is not None:
            self.write_observer(header)
        self.write_reference_constants(header)
        return header
