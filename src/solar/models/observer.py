"""
Solar observer geometry.

Computes the position of a terrestrial observatory in solar coordinate
systems for a single observation time.

This class provides the topocentric observer quantities commonly written
to FITS headers, including

    HGLN_OBS
    HGLT_OBS
    CRLN_OBS
    CRLT_OBS
    DSUN_OBS

The quantities are computed lazily from Astropy/SunPy coordinate
transformations and retain their physical units.
"""
from typing import Self
from datetime import datetime
import numpy as np

from astropy.io import fits
import astropy.units as u
from astropy.coordinates import SkyCoord, Distance, Longitude, Latitude, get_body_barycentric_posvel, Angle
from astropy.time import Time
from sunpy.coordinates.frames import (
    HeliographicCarrington,
    HeliographicStonyhurst,
)

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.solar.models.observatory import Observatory
from src.solar.constants import RSUN_REF


@dataclass_model
class SolarObserverGeometry(Serializable):
    """
    Solar coordinates of a terrestrial observer.

    Parameters
    ----------
    observatory
        Fixed terrestrial observing site.

    obstime
        Observation time.
    """

    observatory: Observatory
    obstime: Time | datetime

    def __post_init__(self) -> None:
        if not isinstance(self.obstime, Time):
            object.__setattr__(self, "obstime", Time(self.obstime, scale="utc"))

    # ------------------------------------------------------------------
    # Constructors
    # ------------------------------------------------------------------

    @classmethod
    def from_header(cls, header: fits.Header) -> Self:
        obs = Observatory(
            name="header",
            institution=header.get("ORIGIN", ""),
            department=header.get("OBSVTRY", ""),
            x=Distance(header["OBSGEO-X"] * u.m),
            y=Distance(header["OBSGEO-Y"] * u.m),
            z=Distance(header["OBSGEO-Z"] * u.m),
            info_url=header.get("INFO_URL", ""),
        )

        obstime = Time(header["DATE-OBS"], scale="utc")

        return cls(
            observatory=obs,
            obstime=obstime,
        )

    # ------------------------------------------------------------------
    # Base coordinate
    # ------------------------------------------------------------------

    @property
    def skycoord(self) -> SkyCoord:
        """
        Observatory position in the ITRS frame.
        """
        return self.observatory.skycoord(self.obstime)

    # ------------------------------------------------------------------
    # Solar coordinate systems
    # ------------------------------------------------------------------

    @property
    def stonyhurst(self) -> SkyCoord:
        """
        Observer in the Heliographic Stonyhurst frame.
        """
        return self.skycoord.transform_to(
            HeliographicStonyhurst(
                obstime=self.obstime,
            )
        )

    @property
    def carrington(self) -> SkyCoord:
        """
        Observer in the Heliographic Carrington frame.
        """
        return self.skycoord.transform_to(
            HeliographicCarrington(
                obstime=self.obstime,
                observer="sun",
            )
        )

    # ------------------------------------------------------------------
    # FITS observer quantities
    # ------------------------------------------------------------------

    @property
    def hgln_obs(self) -> Longitude:
        """
        Heliographic Stonyhurst longitude of the observer.
        """
        return Longitude(self.stonyhurst.lon)

    @property
    def hglt_obs(self) -> Latitude:
        """
        Heliographic Stonyhurst latitude of the observer.
        """
        return Latitude(self.stonyhurst.lat)

    @property
    def crln_obs(self) -> Longitude:
        """
        Heliographic Carrington longitude of the observer.
        """
        return Longitude(self.carrington.lon)

    @property
    def crlt_obs(self) -> Latitude:
        """
        Heliographic Carrington latitude of the observer.
        """
        return Latitude(self.carrington.lat)

    @property
    def dsun_obs(self) -> Distance:
        """
        Distance from the observer to the centre of the Sun.
        """
        return Distance(self.carrington.radius)

    @property
    def rsun_obs(self) -> Angle:
        return Angle(np.arcsin(RSUN_REF / self.dsun_obs).to(u.arcsec))

    # ------------------------------------------------------------------
    # Convenience values
    # ------------------------------------------------------------------

    @property
    def hgln_obs_deg(self) -> float:
        """Stonyhurst longitude [deg]."""
        return self.hgln_obs.deg

    @property
    def hglt_obs_deg(self) -> float:
        """Stonyhurst latitude [deg]."""
        return self.hglt_obs.deg

    @property
    def crln_obs_deg(self) -> float:
        """Carrington longitude [deg]."""
        return self.crln_obs.deg

    @property
    def crlt_obs_deg(self) -> float:
        """Carrington latitude [deg]."""
        return self.crlt_obs.deg

    @property
    def dsun_obs_m(self) -> float:
        """ObserverSun distance [m]."""
        return self.dsun_obs.m


    @property
    def radial_velocity(self) -> u.Quantity:
        pos_e, vel_e = get_body_barycentric_posvel("earth", self.obstime)
        pos_s, vel_s = get_body_barycentric_posvel("sun", self.obstime)
        pos_o, vel_o = self.observatory.location.get_gcrs_posvel(self.obstime)
        r = (pos_e - pos_s) + pos_o
        v = (vel_e - vel_s) + vel_o
        return (v.dot(r) / r.norm()).to(u.m / u.s)
