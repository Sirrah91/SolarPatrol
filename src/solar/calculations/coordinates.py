import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from astropy.coordinates import SkyCoord
from sunpy.coordinates import Helioprojective, HeliographicStonyhurst

from src.solar.models.observer import SolarObserverGeometry


# ------------------------------------------------------------
# PIXEL → HPC
# ------------------------------------------------------------

def pixels_to_hpc(header: fits.Header) -> SkyCoord:
    ny, nx = header["NAXIS2"], header["NAXIS1"]

    wcs = WCS(header)
    y, x = np.ogrid[:ny, :nx]

    hpc = wcs.pixel_to_world(x, y)

    observer = SolarObserverGeometry.from_header(header)

    return SkyCoord(
        Tx=hpc.Tx,
        Ty=hpc.Ty,
        frame=Helioprojective(
            observer=observer.skycoord,
            obstime=observer.obstime,
        ),
    )


# ------------------------------------------------------------
# HPC → HGS
# ------------------------------------------------------------

def hpc_to_hgs(hpc: SkyCoord) -> SkyCoord:
    return hpc.transform_to(
        HeliographicStonyhurst(obstime=hpc.obstime)
    )


def pixels_to_hgs(header: fits.Header) -> SkyCoord:
    return hpc_to_hgs(pixels_to_hpc(header))
