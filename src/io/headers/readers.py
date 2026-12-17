from astropy.io import fits
from astropy.time import Time
import astropy.units as u


def _exposure_from_times(header: fits.Header) -> u.Quantity | None:
    """
    Estimate exposure time from observation timestamps.

    The following combinations are supported (in order of preference):

    - DATE-BEG + DATE-END
    - DATE-OBS + DATE-END
    - DATE-BEG + DATE-AVG
    - DATE-OBS + DATE-AVG

    DATE-OBS is interpreted as the observation start.
    """
    def _time(key: str) -> Time | None:
        value = header.get(key)
        if value is None:
            return None
        try:
            return Time(value, format="isot", scale="utc")
        except Exception:
            return None

    start = _time("DATE-BEG") or _time("DATE-OBS")
    mid = _time("DATE-AVG") or _time("DATE-MID")
    end = _time("DATE-END")

    exposure: u.Quantity | None = None

    if start is not None and end is not None:
        exposure = (end - start).to(u.s)

    elif start is not None and mid is not None:
        exposure = (2 * (mid - start)).to(u.s)

    elif mid is not None and end is not None:
        exposure = (2 * (end - mid)).to(u.s)

    if exposure is None:
        return None

    if exposure <= 0 * u.s:
        return None

    return exposure


def get_exposure(header: fits.Header) -> u.Quantity | None:
    xposure = header.get("XPOSURE")
    if xposure is not None:
        try:
            return float(xposure) * u.s
        except (TypeError, ValueError):
            pass

    nsumexp = header.get("NSUMEXP")
    if nsumexp is not None:
        try:
            count = int(nsumexp)
        except (TypeError, ValueError):
            count = 0

        if count > 1:
            for key in ("TEXPOSUR", "EXPTIME"):
                value = header.get(key)
                if value is not None:
                    try:
                        return count * float(value) * u.s
                    except (TypeError, ValueError):
                        pass

    exptime = header.get("EXPTIME")
    if exptime is not None:
        try:
            return float(exptime) * u.s
        except (TypeError, ValueError):
            pass

    return _exposure_from_times(header)


def get_shape(header: fits.Header) -> tuple[int, int]:
    return header["NAXIS2"], header["NAXIS1"]
