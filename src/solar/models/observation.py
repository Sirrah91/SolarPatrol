"""
Core observation container.

This class represents a fully resolved physical snapshot of a single
solar observation. It aggregates:

     Solar ephemeris (geocentric Sun state)
     Observer geometry (topocentric corrections)
     Image geometry (pixel / disk geometry)
     Basic metadata

It contains no FITS-specific logic and performs no coordinate transforms.
"""
import astropy.units as u
from astropy.time import Time
from astropy.coordinates import Longitude, Latitude, Angle, Distance

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.solar.models.ephemeris import SolarEphemeris
from src.solar.models.observer import SolarObserverGeometry
from src.solar.models.instrument import Instrument
from src.geometry.models import ImageGeometry


@dataclass_model
class SolarObservation(Serializable):
    """
    Fully resolved solar observation state.

    This object is the single provider of truth for all physical quantities
    describing one observation.

    It is intentionally immutable.
    """

    # ------------------------------------------------------------------
    # Core physical components
    # ------------------------------------------------------------------

    ephemeris: SolarEphemeris
    observer: SolarObserverGeometry
    geometry: ImageGeometry
    instrument: Instrument

    exposure: u.Quantity | None

    # ------------------------------------------------------------------
    # Convenience accessors (no recomputation)
    # ------------------------------------------------------------------

    # ---- Ephemeris shortcuts ----

    @property
    def l0(self) -> Longitude:
        return self.ephemeris.l0

    @property
    def b0(self) -> Latitude:
        return self.ephemeris.b0

    @property
    def p_angle(self) -> Angle:
        return self.ephemeris.p_angle

    @property
    def rsun(self) -> Angle:
        return self.ephemeris.radius

    @property
    def obstime(self) -> Time:
        return self.ephemeris.obstime

    # ---- Observer shortcuts ----

    @property
    def crln_obs(self) -> Longitude:
        return self.observer.crln_obs

    @property
    def crlt_obs(self) -> Latitude:
        return self.observer.crlt_obs

    @property
    def hgln_obs(self) -> Longitude:
        return self.observer.hgln_obs

    @property
    def hglt_obs(self) -> Latitude:
        return self.observer.hglt_obs

    @property
    def dsun_obs(self) -> Distance:
        return self.observer.dsun_obs

    # ---- Geometry shortcuts ----

    @property
    def crpix1(self) -> float:
        return self.geometry.crpix1

    @property
    def crpix2(self) -> float:
        return self.geometry.crpix2

    @property
    def cdelt1(self) -> float:
        return self.geometry.pixel_scale_arcsec

    @property
    def cdelt2(self) -> float:
        return self.geometry.pixel_scale_arcsec

    @property
    def solar_radius_px(self) -> float:
        return self.geometry.disk.radius

    @property
    def target_shape(self) -> tuple[int, int]:
        return self.geometry.target_shape
