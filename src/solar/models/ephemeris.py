from astropy.time import Time
from astropy.coordinates import Angle, Longitude, Latitude
from datetime import datetime
import astropy.units as u

from src.core.decorators import dataclass_model
from src.core.models import Serializable


@dataclass_model
class SolarEphemeris(Serializable):
    """Solar ephemeris parameters for a single observation time."""
    obstime: Time | datetime

    l0: Longitude | u.Quantity
    b0: Latitude | u.Quantity
    p_angle: Angle | u.Quantity
    radius: Angle | u.Quantity

    def __post_init__(self) -> None:
        if not isinstance(self.obstime, Time):
            object.__setattr__(self, "obstime", Time(self.obstime, scale="utc"))

        if not isinstance(self.l0, Longitude):
            object.__setattr__(self, "l0", Longitude(self.l0))

        if not isinstance(self.b0, Latitude):
            object.__setattr__(self, "b0", Latitude(self.b0))

        if not isinstance(self.p_angle, Angle):
            object.__setattr__(self, "p_angle", Angle(self.p_angle))

        if not isinstance(self.radius, Angle):
            object.__setattr__(self, "radius", Angle(self.radius))

    @property
    def rotation_angle(self) -> Angle:
        """Image rotation angle to align solar North up [degrees]."""
        return -self.p_angle

    @property
    def carrington_rotation(self) -> int:
        from sunpy.coordinates.sun import carrington_rotation_number
        return int(carrington_rotation_number(self.obstime))
