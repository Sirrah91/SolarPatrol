"""Header Update Utilities."""
from typing import Any

import numpy as np
from astropy.io import fits

from src.config.calibration import CalibrationConfig
from src.core.mapping import flatten_dict
from src.core.logging import get_logger
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path

logger = get_logger("io.headers.utils")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_header_value(value: Any) -> Any:
    """
    Convert a scalar value to a format that Astropy safely accepts as a FITS keyword.

    - ``None``, ``bool``                        → ``str(value)``
    - Non-finite ``float`` / ``int`` (NaN, Inf)  → ``str(value)``
    - Anything else                             → returned unchanged
    """
    if value is None:
        return str(value)

    if isinstance(value, bool):
        return str(value)

    if isinstance(value, (float, int, np.floating, np.integer)):
        if not np.isfinite(value):
            return str(value)

    return value


# ---------------------------------------------------------------------------
# Header updates
# ---------------------------------------------------------------------------

def reset_rotation(header: fits.Header) -> None:
    """
    Replace all rotation-related WCS keywords with the identity transform.
    """
    header["CROTA2"] = (0.0, "[deg] Rotation angle (reset to 0)")
    header["ANGLE"] = (0.0, "[deg] Rotation angle (= CROTA2) (reset to 0)")

    header["SOLAR_P0"] = (0.0, "[deg] Solar P angle (reset to 0)")

    header["PC1_1"] = (1.0, "Identity transform PC1_1")
    header["PC1_2"] = (0.0, "Identity transform PC1_2")
    header["PC2_1"] = (0.0, "Identity transform PC2_1")
    header["PC2_2"] = (1.0, "Identity transform PC2_2")


def alias_keyword(
        header: fits.Header,
        *,
        source: str,
        target: str,
        comment: str | None = None,
) -> None:
    """
    One-way FITS keyword alias.
    """

    if target in header:
        return
    if source not in header:
        return

    header[target] = (
        header[source],
        comment or f"Alias of {source}",
    )


def update_fits_header(
        header: fits.Header,
        header_update_json: dict | None,
) -> fits.Header:
    """
    Apply a dictionary of keyword updates to *header*.

    Values may be raw scalars or ``{"value": ..., "comment": ...}`` dicts.
    """
    if not header_update_json:
        return header
    for key, entry in header_update_json.items():
        if isinstance(entry, dict) and "value" in entry:
            header.set(key, entry["value"], entry.get("comment", ""))
        else:
            header[key] = entry
    return header


def add_sol_standard_to_header(
        header: fits.Header,
        sol_list: list[str],
) -> fits.Header:
    """Add SOL-standard event identifiers to *header*."""
    header.set("SOLCOUNT", len(sol_list), "Number of SOL standard entries")
    for i, sol in enumerate(sol_list):
        key = f"SOL{i}"
        if len(key) <= 8:
            header.set(key, sol, "SOL standard")
        else:
            header[f"HIERARCH {key}"] = sol
    return header


def create_args_header(args_dict: dict) -> fits.Header:
    """
    Build a FITS header from an arbitrary nested key-value dict using HIERARCH keys.
    """
    header = fits.Header()

    # 1. Flatten the configuration hierarchy and compress extreme keys
    flat_args = clean_config_for_fits(flatten_dict(args_dict, sep="."))

    # 2. Iterate and append safely
    for key, value in flat_args.items():
        # Clean collection sequences into safe flat strings (e.g., ('FL',) -> 'FL')
        if isinstance(value, (list, tuple, set)):
            value = ", ".join(str(item) for item in value)

        try:
            header[f"HIERARCH {key}"] = _safe_header_value(value)
        except Exception as exc:
            header.add_comment(f"{key} = {value} (fallback: {exc})")

    return header


def clean_config_for_fits(flat_config: dict) -> dict:
    """Shortens extreme nested dot-notation keys to prevent FITS CONTINUE bugs."""
    fits_ready = {}
    for key, value in flat_config.items():
        # Strip long repeating prefixes to save card space
        short_key = key
        if short_key.startswith("observation.instrument.cloud_thresholds."):
            short_key = short_key.replace("observation.instrument.cloud_thresholds.", "INST.CLD_THR.")
        elif short_key.startswith("observation.instrument.wavelength.default_cloud_thresholds."):
            short_key = short_key.replace("observation.instrument.wavelength.default_cloud_thresholds.", "WAVE.CLD_THR.")
        elif short_key.startswith("observation.instrument.wavelength."):
            short_key = short_key.replace("observation.instrument.wavelength.", "WAVE.")
        elif short_key.startswith("observation.instrument."):
            short_key = short_key.replace("observation.instrument.", "INST.")
        elif short_key.startswith("observation.observatory."):
            short_key = short_key.replace("observation.observatory.", "OBS.")

        # FITS struggles parsing float('inf') or float('nan') into standard cards
        # Convert them explicitly to clean strings or fixed placeholders
        import math
        if isinstance(value, float):
            if math.isinf(value):
                value = "INF"
            elif math.isnan(value):
                value = "NAN"

        fits_ready[short_key] = value
    return fits_ready


# ---------------------------------------------------------------------------
# History strings
# ---------------------------------------------------------------------------

def header_history(
        calibration: CalibrationConfig,
        *,
        origin: str,
        use_fast_algorithms: bool = False,
        hek_provider: str | None = None,
) -> list[str]:
    """
    Build HISTORY strings that document the processing steps applied.

    Parameters
    ----------
    calibration : CalibrationConfig
        Holds dark/flat paths and correction flags.
    origin : str, optional
        ``"raw"`` or ``"IDL"`` triggers the bit-shift conversion note.
    use_fast_algorithms : bool, optional
        Selects "global" vs "local" thresholding in the background note.
    hek_provider : str or None, optional
        If it contains ``"patrol"``, a HEK-query note is prepended.

    Returns
    -------
    list[str]
        HISTORY lines in chronological processing order.
    """
    lines: list[str] = []

    if hek_provider and "patrol" in hek_provider.lower():
        lines.append("HEK table created from query of Solar Patrol service.")

    if origin != "Python":
        lines.append("Converted from 12-bit camera to 16-bit integer.")

    if calibration.dark_frame_file and is_file(parse_path(calibration.dark_frame_file)):
        lines.append(f"Dark frame correction: {calibration.dark_frame_file}.")

    if calibration.flat_field_file and is_file(parse_path(calibration.flat_field_file)):
        lines.append(f"Flat field correction: {calibration.flat_field_file}.")

    if calibration.apply_derotation:
        lines.append("Derotation: North on top, west on right.")

    if calibration.background_value is not None:
        method = "global" if use_fast_algorithms else "local"
        lines.append(f"Background removed with {method} thresholding.")

    lines.append("Solar centre shifted to fits_image centre and padded to final shape.")

    if calibration.apply_ld_correction:
        lines.append("5th order limb darkening polynomial correction.")

    return lines


def add_history_to_header(header: fits.Header, *, history: list[str]) -> fits.Header:
    """Convenience helper to append raw history strings directly to a header instance."""
    header = header.copy()
    for line in history:
        header.add_history(line)
    return header


# ---------------------------------------------------------------------------
# Values rounding
# ---------------------------------------------------------------------------

def safe_round(number: float | None, prec: int | None = 6) -> float | None:
    if number is None:
        return None
    return round(number, prec) if prec is not None else number
