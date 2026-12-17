"""Solar Physics Fundamentals (Constants)."""
import numpy as np
import astropy.units as u
from astropy.coordinates import Distance, Angle

#: Reference solar radius in meters
RSUN_REF: Distance = Distance(695_700_000.0 * u.m)

#: Reference solar distance in meters
DSUN_REF: Distance = Distance(1.0 * u.AU)

#: Reference apparent solar radius at 1 AU.
RSUN_REF_ANGULAR: Angle = Angle(np.arcsin(RSUN_REF / DSUN_REF).to(u.arcsec))
