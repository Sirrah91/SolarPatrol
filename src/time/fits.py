"""FITS-based time extraction."""
from datetime import datetime
from pathlib import Path

from astropy.io import fits

from src.core.logging import get_logger
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path
from src.time.parsing import parse_datetime

logger = get_logger("time.fits")


def time_from_header(
        filename: Path | str,
        hdu_index: int = -1,
) -> datetime | None:
    """
    Read observation time from FITS header.
    """
    filename = parse_path(filename)

    if not is_file(filename):
        return None

    try:
        date_obs = fits.getheader(filename, ext=hdu_index).get("DATE-OBS", "")
        return parse_datetime(date_obs)

    except Exception:
        return None
