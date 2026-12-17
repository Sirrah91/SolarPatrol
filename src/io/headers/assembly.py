"""High-Level Orchestration for Final FITS Header Assembly."""
from astropy.io import fits

from src.core.types import SOLIdList
from src.io.headers.utils import (
    add_sol_standard_to_header,
    update_fits_header,
)
from src.io.headers.context import FITSContext
from src.io.headers.builder import build_fits_header
from src.solar.models.observation import SolarObservation


def assemble_final_fits_header(
    *,
    observation: SolarObservation,
    context: FITSContext,
    sol_ids: SOLIdList,
    header_update_json: dict | None,
) -> fits.Header:
    """
    Assemble the final FITS header.

    This function orchestrates the final metadata generation but performs
    no physical calculations itself.
    """

    # ---------------------------------------------------------
    # Build complete FITS header (includes WCS)
    # ---------------------------------------------------------

    header = build_fits_header(
        obs=observation,
        context=context,
    )

    # ---------------------------------------------------------
    # SOL-standard metadata
    # ---------------------------------------------------------

    add_sol_standard_to_header(
        header=header,
        sol_list=sol_ids,
    )

    # ---------------------------------------------------------
    # User overrides
    # ---------------------------------------------------------

    update_fits_header(
        header=header,
        header_update_json=header_update_json,
    )

    return header
