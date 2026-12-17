"""Backward compatibility aliases for FITS headers.

This module keeps keyword aliases and historical header support together.
recompute_legacy_keywords is an exceptional legacy-reader path; new headers
should get their canonical WCS from SolarWCS.
"""
from __future__ import annotations

import numpy as np
from astropy.io import fits
from astropy.time import Time

from src.core.decorators import dataclass_model
from src.core.logging import get_logger
from src.core.models import Serializable
from src.io.headers.models.base import HeaderWriter
from src.io.headers.utils import alias_keyword


logger = get_logger("geometry.wcs.compatibility")


def _try_reconstruct_canonical_wcs(header: fits.Header) -> fits.Header:
    """Fill missing canonical WCS from a complete legacy set, atomically."""
    legacy_wcs = ("NAXIS1", "NAXIS2", "XCEN", "YCEN", "XSCALE", "YSCALE", "P_ANGLE")
    canonical_wcs = ("CRVAL1", "CRVAL2", "CDELT1", "CDELT2", "CROTA2", "CRPIX1", "CRPIX2")
    if all(key in header for key in canonical_wcs) or not all(key in header for key in legacy_wcs):
        return header

    # Work on a copy: recompute_legacy_keywords can populate some cards before
    # discovering a singular/partial solution. Only commit a complete result.
    candidate = header.copy()
    try:
        recompute_legacy_keywords(candidate)
    except ValueError as exc:
        logger.warning("Skipping HMI-style WCS reconstruction from legacy metadata: %s", exc)
        return header

    if not all(key in candidate for key in canonical_wcs):
        logger.warning("Skipping incomplete HMI-style WCS reconstruction from legacy metadata.")
        return header

    for key in canonical_wcs:
        if key not in header:
            header.set(key, candidate[key], candidate.comments[key])
    return header


def add_hmi_compatibility(header: fits.Header) -> fits.Header:
    """Add commonly consumed HMI-style time aliases from canonical times.

    The timestamps are copied/converted only; this performs no observation
    timing or physical correction. Existing destination keywords are kept.
    """
    _try_reconstruct_canonical_wcs(header)

    for date_key, mjd_key, label in (
        ("DATE-BEG", "MJD-BEG", "observation start"),
        ("DATE-AVG", "MJD-AVG", "observation midpoint"),
        ("DATE-END", "MJD-END", "observation end"),
    ):
        if mjd_key in header or date_key not in header:
            continue
        try:
            timestamp = Time(header[date_key], scale="utc")
        except (TypeError, ValueError) as exc:
            logger.warning("Cannot derive %s from %s: %s", mjd_key, date_key, exc)
            continue
        header.set(mjd_key, timestamp.mjd, f"[d] MJD at {label}")

    # MJDREF and DATEREF are two representations of the same WCS time
    # reference epoch. Do not derive MJDREF from DATE-BEG: DATEREF may differ.
    if "MJDREF" not in header and "DATEREF" in header:
        try:
            scale = str(header.get("TIMESYS", "UTC")).strip().lower()
            reference_time = Time(header["DATEREF"], scale=scale)
        except (TypeError, ValueError) as exc:
            logger.warning("Cannot derive MJDREF from DATEREF: %s", exc)
        else:
            header.set(
                "MJDREF",
                reference_time.mjd,
                "[d] MJD of the WCS time reference (= DATEREF)",
            )

    alias_keyword(
        header,
        source="DATE-BEG",
        target="DATE-OBS",
        comment="[UTC] Nominal observation time (= DATE-BEG)",
    )
    alias_keyword(
        header,
        source="DATE-BEG",
        target="T_OBS",
        comment="[UTC] Nominal observation time (= DATE-BEG)",
    )
    alias_keyword(
        header,
        source="MJD-BEG",
        target="MJD-OBS",
        comment="[d] Modified Julian Date of observation (= MJD-BEG)",
    )

    return header


def add_hinode_compatibility(header: fits.Header) -> fits.Header:
    """Add legacy Hinode-style aliases from canonical WCS keywords."""
    alias_keyword(
        header,
        source="OBSRVTRY",
        target="OBSVTRY",
        comment="Observatory (= OBSRVTRY)",
    )
    alias_keyword(
        header,
        source="CROTA2",
        target="ANGLE",
        comment="[deg] Rotation angle (= CROTA2)",
    )
    alias_keyword(
        header,
        source="RSUN_OBS",
        target="RSUN_ARC",
        comment="[arcsec] Observed solar radius (= RSUN_OBS)",
    )
    alias_keyword(
        header,
        source="CDELT1",
        target="XSCALE",
        comment="[arcsec/px] Image scale of axis 1 (= CDELT1)",
    )
    alias_keyword(
        header,
        source="CDELT2",
        target="YSCALE",
        comment="[arcsec/px] Image scale of axis 2 (= CDELT2)",
    )
    return header


@dataclass_model
class FITSCompatibility(HeaderWriter, Serializable):
    """Apply the selected sets of historical aliases to a header."""

    hmi: bool = True
    hinode: bool = True

    def apply(self, header: fits.Header) -> fits.Header:
        if self.hmi:
            add_hmi_compatibility(header)
        if self.hinode:
            add_hinode_compatibility(header)
        return header


def apply_fits_compatibility(header: fits.Header) -> fits.Header:
    """Backward-compatible functional entry point; apply both alias sets."""
    return FITSCompatibility().apply(header)


def recompute_legacy_keywords(header: fits.Header) -> fits.Header:
    """Reconstruct missing canonical WCS keywords from a legacy header.

    Legacy input: NAXIS1/2, XCEN/YCEN, XSCALE/YSCALE, P_ANGLE.
    Reconstructed when missing: CRVAL1/2, CDELT1/2, CROTA2, CRPIX1/2.
    Existing canonical keywords are preserved. This function is for old
    headers being read, not for building new headers.
    """
    required = ("NAXIS1", "NAXIS2", "XCEN", "YCEN", "XSCALE", "YSCALE", "P_ANGLE")
    if not all(key in header for key in required):
        logger.warning(
            "Legacy WCS compatibility: insufficient legacy metadata "
            "to reconstruct canonical WCS keywords."
        )
        return header

    if "CDELT1" not in header:
        header["CDELT1"] = (float(header["XSCALE"]), "[arcsec/px] Reconstructed from XSCALE")
    if "CDELT2" not in header:
        header["CDELT2"] = (float(header["YSCALE"]), "[arcsec/px] Reconstructed from YSCALE")

    if "CRVAL1" not in header:
        header["CRVAL1"] = (0.0, "[arcsec] Reference helioprojective longitude")
    if "CRVAL2" not in header:
        header["CRVAL2"] = (0.0, "[arcsec] Reference helioprojective latitude")

    if "CROTA2" not in header:
        header["CROTA2"] = (-float(header["P_ANGLE"]), "[deg] Reconstructed from -P_ANGLE")

    if "CRPIX1" in header and "CRPIX2" in header:
        return header
    if "CRPIX1" in header or "CRPIX2" in header:
        logger.warning(
            "Legacy WCS compatibility: only one of CRPIX1/CRPIX2 is present; "
            "refusing to reconstruct the missing keyword."
        )
        return header

    naxis1, naxis2 = float(header["NAXIS1"]), float(header["NAXIS2"])
    xcen, ycen = float(header["XCEN"]), float(header["YCEN"])
    cdelt1, cdelt2 = float(header["CDELT1"]), float(header["CDELT2"])
    crval1, crval2 = float(header["CRVAL1"]), float(header["CRVAL2"])
    crota2 = float(header["CROTA2"])

    angle = np.deg2rad(crota2)
    cos_a, sin_a = np.cos(angle), np.sin(angle)
    y1 = (
        xcen - crval1
        - cdelt1 * cos_a * (naxis1 + 1.0) / 2.0
        + cdelt2 * sin_a * (naxis2 + 1.0) / 2.0
    )
    y2 = (
        ycen - crval2
        - cdelt1 * sin_a * (naxis1 + 1.0) / 2.0
        - cdelt2 * cos_a * (naxis2 + 1.0) / 2.0
    )
    a1, a2 = -cdelt1 * cos_a, -cdelt1 * sin_a
    b1, b2 = cdelt2 * sin_a, -cdelt2 * cos_a
    determinant = a1 * b2 - a2 * b1

    if not np.isfinite(determinant) or np.isclose(determinant, 0.0):
        raise ValueError(
            "Cannot reconstruct CRPIX1/CRPIX2 from legacy XCEN/YCEN "
            f"metadata: invalid or singular geometry (determinant={determinant!r})."
        )

    crpix1 = (y1 * b2 - y2 * b1) / determinant
    crpix2 = (a1 * y2 - a2 * y1) / determinant
    if not np.isfinite(crpix1) or not np.isfinite(crpix2):
        raise ValueError(
            "Cannot reconstruct CRPIX1/CRPIX2 from legacy XCEN/YCEN "
            f"metadata: obtained invalid values ({crpix1!r}, {crpix2!r})."
        )

    header["CRPIX1"] = (crpix1, "[px] Reconstructed from XCEN/YCEN+XSCALE/YSCALE")
    header["CRPIX2"] = (crpix2, "[px] Reconstructed from XCEN/YCEN+XSCALE/YSCALE")
    logger.warning(
        "Legacy WCS compatibility: reconstructed CRPIX1=%.6f and CRPIX2=%.6f "
        "from XCEN/YCEN + XSCALE/YSCALE.",
        crpix1,
        crpix2,
    )
    return header
