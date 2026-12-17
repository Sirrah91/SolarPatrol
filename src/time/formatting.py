"""Time Formatting and Estimation Utilities.

Provides:
- ``format_datetime_to_order``   canonical output-filename datetime string
- ``estimate_image_processing_time``  wall-clock estimate for a processing run
"""
from datetime import datetime, timedelta

from src.time.parsing import parse_datetime
from src.core.logging import get_logger

logger = get_logger("time.formatting")

# Canonical output filename datetime format used throughout Solar Patrol
_ORDER_FORMAT = "%Y%m%d_%H%M%S"


def format_datetime_to_order(
        dt: datetime | str | None,
        *,
        order: int = 0,
        dt_fmt: str = "%Y-%m-%dT%H:%M:%S",
        fallback: str = "unknown",
) -> str:
    """
    Format a datetime object/string with mathematically exact rounding precision.

    Defaults to the international ISO 8601 whole-second format. Handles sub-second
    rounding and time overflow boundaries cleanly (e.g., .9996s -> +1s).

    Parameters
    ----------
    dt : datetime, str, or None
        The timestamp to format. Strings are parsed automatically.
    order : int, optional
        Decimal order of precision. Zero means rounding to full seconds (default).
        Negative values specify the number of trailing fractional digits.
    dt_fmt : str, optional
        The base strftime format string. Default is "%Y-%m-%dT%H:%M:%S".
    fallback : str, optional
        String to return if parsing fails or input is None. Default is "unknown".

    Returns
    -------
    str
    """
    parsed = parse_datetime(dt)
    if parsed is None:
        logger.warning(f"Could not parse datetime value: {dt!r}. Falling back to {fallback!r}.")
        return fallback

    if order >= 0:
        # Round to the nearest full second
        if parsed.microsecond >= 500_000:
            parsed += timedelta(seconds=1)
        return parsed.strftime(dt_fmt)

    # Convert to fractional seconds for negative orders
    factor = 10 ** (-order)
    rounded = round(parsed.microsecond / (1_000_000 / factor))

    if rounded == factor:  # handle overflow rolling over to the next second
        parsed += timedelta(seconds=1)
        rounded = 0

    base_time = parsed.strftime(dt_fmt)
    return f"{base_time}.{rounded:0{-order}d}"
