"""Observatory registry."""
from functools import lru_cache
from typing import TypeAlias, Literal

import astropy.units as u
from astropy.coordinates import Distance

from src.solar.models.observatory import Observatory

_BUILDERS = {
    "ondrejov": lambda: Observatory(
        name="Ondrejov",
        display_name="SPS/ASU CAS, Ondrejov",
        institution="Astronomical Institute of the CAS, 25165 Ondrejov",
        department="Solar Department, Astronomical Institute",
        info_url="https://www.asu.cas.cz/~sunwatch/",
        x=Distance(3_979_750.0 * u.m),
        y=Distance(1_050_155.0 * u.m),
        z=Distance(4_856_733.0 * u.m),
    ),
}

ObservatoryKey: TypeAlias = Literal[*_BUILDERS.keys()]


@lru_cache(maxsize=None)
def get_observatory(key: ObservatoryKey) -> Observatory:
    """
    Return observatory by registry key, constructing it lazily on first
    request. Result is cached, so repeated calls for the same key return
    the same object without rebuilding.
    """
    try:
        return _BUILDERS[key.lower()]()
    except KeyError:
        available = ", ".join(sorted(_BUILDERS))
        raise ValueError(
            f"Unknown observatory '{key}'. Available observatories: {available}."
        )
