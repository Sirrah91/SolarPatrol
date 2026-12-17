"""Solar Ephemeris Calculations."""
import numpy as np
from datetime import datetime, timezone
from astropy.time import Time
import astropy.units as u
from astropy.coordinates import Angle, Longitude, Latitude
from sunpy.coordinates import sun

from src.solar.models.observatory import Observatory
from src.solar.models.ephemeris import SolarEphemeris


def _compute_ephemeris_fast(datetime_obj: datetime) -> SolarEphemeris:
    """
    Fast approximate solar ephemeris calculation (low-order polynomial).

    Suitable for rough estimates where sub-arcminute accuracy is not required.
    """
    year, month, day, hour = (
        datetime_obj.year, datetime_obj.month,
        datetime_obj.day,  datetime_obj.hour,
    )

    # Julian Date calculation
    if month < 3:
        jd = (365 * year + day + 31 * (month - 1)
              + ((year - 1) // 4)
              - int(0.75 * ((year - 1) // 100 + 1))
              + 1721059)
    else:
        jd = (365 * year + day + 31 * (month - 1)
              - int(0.4 * month + 2.3)
              + (year // 4)
              - int(0.75 * (year // 100 + 1))
              + 1721059)

    jd += hour / 24. + 0.5
    if month > 2 and year > 2000:
        jd += 1

    T = (jd - 2415020) / 36525.0
    tt = year - 1850

    E = 0.409318494 - 0.000227862 * T
    om1 = 4.523602532 - 33.75714512 * T
    om2 = 1.285725882 + 0.000243618 * tt
    g = 6.25658358 + 628.3019452 * T
    I = 0.12653637
    MM = (360 - 360 / 25.38 * (jd - 2398220)) * np.pi / 180.

    lam = (4.881530777 + 628.3319504 * T
           + 0.033452143 * np.sin(g)
           + 0.000349065 * np.sin(2 * g)
           - 0.000082418 * np.sin(om1))

    x = np.atan(-np.cos(lam) * np.tan(E))
    y = np.atan(-np.cos(lam - om2) * np.tan(I))
    P = x + y

    tanB = np.sin(lam - om2) * np.sin(I)
    B = np.atan(tanB / np.sqrt(1 - tanB ** 2))

    cosLM = -np.cos(lam - om2) / np.cos(B)
    sinLM = -np.sin(lam - om2) * np.cos(I) / np.cos(B)

    if cosLM == 0:
        L = np.pi / 2 if sinLM > 0 else 3 * np.pi / 2
    else:
        L = MM + np.arctan(sinLM / cosLM)

    L = (L / (2 * np.pi))
    L = (L - np.ceil(L)) * 2 * np.pi

    if sinLM > 0 > cosLM or sinLM < 0 and cosLM < 0:
        L += 3 * np.pi
    elif sinLM > 0 and cosLM > 0 or sinLM < 0 < cosLM:
        L += 2 * np.pi

    if L > 2 * np.pi:
        L -= 2 * np.pi

    ro = 0.00465993 / (1 - 0.01672 * np.cos(g))

    return SolarEphemeris(
        obstime=Time(datetime_obj, scale="utc"),
        l0=Longitude(L * u.rad).to(u.deg),
        b0=Latitude(B * u.rad).to(u.deg),
        p_angle=Angle(P * u.rad).to(u.deg),
        radius=Angle(ro * u.rad).to(u.arcsec),
    )


def get_solar_ephemeris(
        datetime_obj: datetime | None = None,
        *,
        use_fast_algorithms: bool = False
) -> SolarEphemeris:
    """
    Compute solar ephemeris parameters L0, B0, P, and angular radius.

    Parameters
    ----------
    datetime_obj : datetime
        The observation time (UTC). If None, uses current time.
    use_fast_algorithms : bool, optional
        ``True`` → fast polynomial approximation (sub-arcminute accuracy).
        ``False`` → full Astropy/SunPy computation (arcsecond accuracy).

    Returns
    -------
    SolarEphemeris
        Solar ephemeris parameters L0, B0, P-angle and apparent radius.
    """
    if datetime_obj is None:
        datetime_obj = datetime.now(timezone.utc)

    if use_fast_algorithms:
        return _compute_ephemeris_fast(datetime_obj)

    t = Time(datetime_obj, scale="utc")

    return SolarEphemeris(
        obstime=t,
        l0=sun.L0(t),
        b0=sun.B0(t),
        p_angle=sun.P(t),
        radius=sun.angular_radius(t),
    )


def get_rotation_angle(
        obstime: Time | datetime | None = None,
        *,
        observatory: Observatory | None = None,
) -> float:
    """
    Compute the solar rotation angle (P-angle).

    Parameters
    ----------
    obstime
        Observation time. If omitted, the current UTC time is used.

    observatory
        Observatory used for the topocentric correction.
        If omitted, the geocentric P-angle is returned.

    Returns
    -------
    float
        Solar rotation angle in degrees.
    """
    if obstime is None:
        obstime = Time.now()

    if not isinstance(obstime, Time):
        obstime = Time(obstime, scale="utc")

    if observatory is None:
        return -sun.P(obstime).deg

    return sun.orientation(
        observatory.location,
        time=obstime,
    ).deg
