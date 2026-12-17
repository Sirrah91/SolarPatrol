""""Observatories"""
from astropy.coordinates import SkyCoord, EarthLocation, ITRS, Distance, Longitude, Latitude
import astropy.units as u
from astropy.time import Time
from typing import Self

from src.core.decorators import dataclass_model
from src.core.models import Serializable


@dataclass_model
class Observatory(Serializable):
    """
    Fixed terrestrial observing site.

    This class contains only properties intrinsic to the observatory.
    No observation-time-dependent solar quantities are stored here.
    """

    name: str
    display_name: str = ""

    institution: str = ""
    department: str = ""

    x: Distance | u.Quantity
    y: Distance | u.Quantity
    z: Distance | u.Quantity

    info_url: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.x, Distance):
            object.__setattr__(self, "x", Distance(self.x))

        if not isinstance(self.y, Distance):
            object.__setattr__(self, "y", Distance(self.y))

        if not isinstance(self.z, Distance):
            object.__setattr__(self, "z", Distance(self.z))

        if not self.display_name:
            object.__setattr__(self, "display_name", self.name)

    # ------------------------------------------------------------------
    # Alternative constructors
    # ------------------------------------------------------------------

    @classmethod
    def from_geodetic(
            cls,
            *,
            name: str,
            lon: Longitude | u.Quantity,
            lat: Latitude | u.Quantity,
            height: Distance | u.Quantity,
            display_name: str = "",
            institution: str = "",
            department: str = "",
            info_url: str = "",
    ) -> Self:
        """
        Create an observatory from geodetic coordinates.

        Parameters
        ----------
        name
            Internal observatory name.
        lon
            Geodetic longitude.
        lat
            Geodetic latitude.
        height
            Height above the reference ellipsoid.
        display_name
            Optional human-readable name. Defaults to ``name``.
        institution
            Institution operating the observatory.
        department
            Department associated with the observatory.
        info_url
            Optional information URL.
        """
        location = EarthLocation.from_geodetic(
            lon=lon,
            lat=lat,
            height=height,
        )

        return cls(
            name=name,
            display_name=display_name,
            institution=institution,
            department=department,
            x=location.x,
            y=location.y,
            z=location.z,
            info_url=info_url,
        )

    # ------------------------------------------------------------------
    # Representation
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(\n"
            f"    name={self.name!r},\n"
            f"    display_name={self.display_name!r},\n"
            f"    institution={self.institution!r},\n"
            f"    department={self.department!r},\n"
            f"    lon={self.lon},\n"
            f"    lat={self.lat},\n"
            f"    height={self.height},\n"
            f"    info_url={self.info_url!r},\n"
            ")"
        )

    # ------------------------------------------------------------------
    # Earth location
    # ------------------------------------------------------------------

    @property
    def location(self) -> EarthLocation:
        """Observatory location."""
        return EarthLocation(
            x=self.x,
            y=self.y,
            z=self.z,
        )

    @property
    def lon(self) -> Longitude:
        """Geodetic longitude."""
        return Longitude(self.location.lon)

    @property
    def lat(self) -> Latitude:
        """Geodetic latitude."""
        return Latitude(self.location.lat)

    @property
    def height(self) -> Distance:
        """Height above the reference ellipsoid."""
        return Distance(self.location.height)

    # ------------------------------------------------------------------
    # Cartesian coordinates
    # ------------------------------------------------------------------

    @property
    def xyz(self) -> tuple[Distance, Distance, Distance]:
        """ITRS Cartesian coordinates."""
        return self.x, self.y, self.z

    # ------------------------------------------------------------------
    # Coordinate helpers
    # ------------------------------------------------------------------

    def skycoord(self, obstime: Time | None = None) -> SkyCoord:
        """
        Observatory position as an ITRS SkyCoord.

        Parameters
        ----------
        obstime
            Observation time. Only required when transforming to
            time-dependent coordinate systems.
        """
        return SkyCoord(
            x=self.x,
            y=self.y,
            z=self.z,
            representation_type="cartesian",
            frame=ITRS(obstime=obstime),
        )
