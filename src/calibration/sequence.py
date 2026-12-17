"""Calibration Sequence."""
from pathlib import Path

import numpy as np
from astropy.io import fits

from src.calibration.background import (
    remove_limb_darkening,
    replace_background_with_value,
)
from src.calibration.instrumental import dark_frame_correction, flat_field_correction
from src.calibration.transformation import derot_image
from src.calibration.models import CalibrationFrames, Calibration, limb_darkening_model
from src.config.masks import MaskConfig
from src.core.constants import USE_FAST_ALGORITHMS_DEFAULT
from src.core.logging import get_logger
from src.core.types import (
    RawFrame,
    CalibratedFrame,
    CalibrationArray,
    AnySolarArray,
    ProcessedFrame,
    CalibratedImageArray
)
from src.geometry.models import CenteredFrame, Circle, SolarDisk
from src.masks.disk import prominence_inclusive_mask, solar_foreground_mask
from src.io.fits import read_fits
from src.io.models import FitsImage
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path
from src.solar.calculations.mu import compute_mu_observer, compute_mu_approx
from src.solar.calculations.ephemeris import get_rotation_angle
from src.solar.models.wavelength import Wavelength


logger = get_logger("calibration.sequence")


# ---------------------------------------------------------------------------
# Frame loaders
# ---------------------------------------------------------------------------

def load_calibration_frames(
        *,
        dark_file: Path | str | None,
        flat_file: Path | str | None,
) -> CalibrationFrames:
    """
    Load dark and flat calibration frames from disk.

    Parameters
    ----------
    dark_file, flat_file : Path or None
        Paths to the dark-frame and flat-field FITS files.  ``None`` skips
        that correction step.

    Returns
    -------
    CalibrationFrames

    Raises
    ------
    ValueError
        If a path is given but the file does not exist.
    """
    dark: CalibrationArray | None = None
    flat: CalibrationArray | None = None

    dark_file = parse_path(dark_file)
    flat_file = parse_path(flat_file)

    if dark_file is not None:
        if not is_file(dark_file):
            raise ValueError(f"Dark frame file not found:\n\t{dark_file}")
        dark: CalibrationArray = read_fits(dark_file).data
        logger.debug("Loaded dark frame: %s", dark_file)

    if flat_file is not None:
        if not is_file(flat_file):
            raise ValueError(f"Flat field file not found:\n\t{flat_file}")
        flat: CalibrationArray = read_fits(flat_file).data
        logger.debug("Loaded flat field: %s", flat_file)

    return CalibrationFrames(dark=dark, flat=flat)


# ---------------------------------------------------------------------------
# Limb-darkening model
# ---------------------------------------------------------------------------

def build_limb_darkening_model(
        header: fits.Header,
        wavelength: Wavelength,
        *,
        use_fast_algorithms: bool = USE_FAST_ALGORITHMS_DEFAULT,
) -> CalibrationArray | None:
    """
    Prepare the limb-darkening model for a given observation.

    Parameters
    ----------
    header : fits.Header
        FITS header with WCS metadata.  An empty header returns ``None``.
    wavelength : Wavelength
        Observed wavelength.
    use_fast_algorithms : bool
        ``True`` → radial µ approximation.  ``False`` → full observer geometry.

    Returns
    -------
    CalibrationArray or None
        2-D limb-darkening model, or ``None`` when correction fails.
    """

    if not header:
        logger.warning("Empty frame header encountered; skipping limb darkening calculations.")
        return None

    try:
        mu = compute_mu_approx(header) if use_fast_algorithms else compute_mu_observer(header)
    except Exception as exc:
        logger.warning("Could not compute µ for LD model (%s); returning None.", exc)
        return None

    model = limb_darkening_model(
        coefs=wavelength.limb_darkening_coefficients,
        mu=np.nan_to_num(mu, nan=0.0)
    )

    logger.debug(
        "LD model prepared (wvl=%s, fast=%s).",
        wavelength.name,
        use_fast_algorithms
    )

    return model


# ---------------------------------------------------------------------------
# Full calibration chain
# ---------------------------------------------------------------------------

def apply_photometric_calibration(
        frame: RawFrame,
        calibration: Calibration,
) -> CalibratedFrame:
    """
    Apply pure instrumental detector corrections (Dark frame & Flat field).

    Extracts the fits_image payload, runs the matrix math adjustments, and returns
    a photometrically uniform data state bound to the original timestamp.
    """
    working_data = frame.data.copy()

    if calibration.frames.has_dark:
        working_data = dark_frame_correction(working_data, calibration.frames.dark)
        logger.debug("Dark frame correction applied.")

    if calibration.frames.has_flat:
        working_data = flat_field_correction(working_data, calibration.frames.flat)
        logger.debug("Flat field correction applied.")

    return CalibratedFrame(data=working_data, time=frame.time)


def apply_geometric_derotation(
        centered_frame: CenteredFrame[AnySolarArray],
        *,
        fill_value: float,
) -> ProcessedFrame:
    """
    Apply topocentric P-Angle derotation to align solar North to the top of the frame.
    """
    # Calculate the exact solar rotation offset based on the embedded timestamp
    angle = get_rotation_angle(obstime=centered_frame.time)

    derotated_matrix = derot_image(
        image=centered_frame.data,
        angle=angle,
        fill_value=fill_value,
    )

    logger.debug(
        "Geometric alignment complete (angle: %.3f deg).",
        angle,
    )

    # Pack both the transformed matrix and the metadata key back into the final asset
    return ProcessedFrame(data=derotated_matrix, time=centered_frame.time)


def apply_limb_darkening_correction(
        fits_image: FitsImage[AnySolarArray],
        wavelength: Wavelength,
        *,
        max_factor: float,
        disk: Circle | None = None,
        use_fast_algorithms: bool = USE_FAST_ALGORITHMS_DEFAULT,
) -> FitsImage[AnySolarArray]:
    """
    Compute and apply the analytical limb-darkening correction to a transformed fits_image.

    Utilizes the populated WCS keywords inside the FITS header to evaluate the
    radial distance model, guarding the off-limb features via an atmosphere mask.
    """

    # 1. Prepare the LD model using the true WCS header inside the container
    ld_model = build_limb_darkening_model(
        header=fits_image.header,
        wavelength=wavelength,
        use_fast_algorithms=use_fast_algorithms,
    )

    if ld_model is None:
        logger.warning("Limb-darkening model preparation failed; returning uncorrected data.")
        return fits_image.data

    # 2. Generate the wide-field mask to preserve prominences
    if disk is None:
        mask = prominence_inclusive_mask(fits_image.data, max_factor=max_factor)
    else:
        mask = disk.disk_mask(shape=fits_image.data.shape, factor=1.01)

    # 3. Apply the intensity flattener
    corrected_data = remove_limb_darkening(fits_image.data, ld_model, mask=mask)
    logger.debug("Post-transform limb-darkening flattening complete.")

    return FitsImage(data=corrected_data, header=fits_image.header)


def apply_background_masking(
        solar_disk: SolarDisk[CalibratedImageArray],
        *,
        config: MaskConfig,
        background_value: float | None,
        use_fast_algorithms: bool = USE_FAST_ALGORITHMS_DEFAULT,
) -> CalibratedImageArray:
    """
    Isolate solar structure and replace sky background with a fixed value.

    The mask always preserves faint off-limb prominences  fast path via
    intensity threshold, slow path via radial-median foreground segmentation.
    Geometric-only clipping is intentionally not used since it discards
    real prominence signal beyond the fitted disk radius.

    Parameters
    ----------
    solar_disk : SolarDisk
        Fitted solar disk with fits_image data.
    config : MaskConfig
        Mask configuration class.
    background_value : float or None, optional
        Value written to background pixels. ``None`` returns the fits_image unchanged.
    use_fast_algorithms : bool, optional
        ``True`` → prominence-inclusive intensity mask (fast).
        ``False`` → radial-median foreground segmentation (precise).
    """
    if background_value is None:
        return solar_disk.data

    if use_fast_algorithms:
        logger.debug("Fast background removal (prominence-inclusive mask).")
        mask = prominence_inclusive_mask(solar_disk.data, max_factor=config.max_factor)
    else:
        logger.debug("Slow (radial-median) background removal.")
        mask = solar_foreground_mask(solar_disk, prominence_threshold=config.prominence_threshold)

    return replace_background_with_value(
        image=solar_disk.data,
        mask=mask,
        background_value=background_value,
    )
