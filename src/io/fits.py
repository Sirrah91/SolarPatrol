"""Low-Level FITS I/O."""
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from astropy.io import fits

from src.config.io import FitsFormatConfig
from src.core.constants import FP, IP
from src.core.image import normalize_image
from src.core.logging import get_logger
from src.core.resources import wait_for_resources
from src.core.types import AnyFitsDataArray, AnySolarArray
from src.io.models import FitsImage
from src.paths.output import OutputFile
from src.paths.parsing import parse_path
from src.io.utils import data_origin

logger = get_logger("io.fits")


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def read_fits(
        filepath: Path | str,
        *,
        hdu_index: int = -1,
) -> FitsImage[AnyFitsDataArray]:
    """
    Read a FITS file and return pixel data + header as a :class:`~src.io.models.FitsImage`.

    Raw 12-bit camera files (origin ``"raw"``): flipped vertically + 4-bit right-shift.
    IDL-origin files: 4-bit right-shift only.

    Parameters
    ----------
    filepath : str or Path
        Path to the FITS file.
    hdu_index : int, optional
        HDU index to read (default ``-1`` = last extension).

    Returns
    -------
    FitsImage
        ``data`` is float32 with NaN/Inf replaced by 0.0.
    """
    filepath = parse_path(filepath)
    logger.debug(f"Reading FITS: {filepath} (HDU={hdu_index})")

    with fits.open(filepath, memmap=False) as hdul:
        hdu = hdul[hdu_index]
        data = np.array(hdu.data)
        header = hdu.header.copy()

    if data is None:
        raise ValueError(f"No data in HDU {hdu_index} of {filepath}.")

    origin = data_origin(header)

    if origin == "raw":
        data = np.flipud(data)
        if not np.issubdtype(data.dtype, np.integer):
            data = data.astype(IP)
        data = data >> 4
        logger.debug("Raw: vertical flip + 4-bit right-shift.")
    elif origin == "IDL":
        if not np.issubdtype(data.dtype, np.integer):
            data = data.astype(IP)
        data = data >> 4
        logger.debug("IDL: 4-bit right-shift.")

    return FitsImage(data=normalize_image(data.astype(FP)), header=header)


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def write_fits(
        output_file: OutputFile,
        fits_image: FitsImage[AnySolarArray],
        config: FitsFormatConfig,
        *,
        primary_header: fits.Header | None = None,
) -> None:
    """
    Write an fits_image and its header to a FITS file.

    Modes
    -----
    ``"standard"`` (default)
        Empty primary HDU + fits_image extension (RICE_1 compressed by default).

    ``"flat"``
        Image stored directly in the primary HDU.

    Parameters
    ----------
    output_file : OutputFile
        The destination path wrapper where the file will be saved.
    fits_image : FitsImage
        The custom container housing the raw floating-point fits_image matrix
        and its metadata header.
    config : FitsFormatConfig
        Configuration object encapsulating serialization parameters, structural
        layouts, and quantization boundaries.
    primary_header : fits.Header, optional
        A standalone header to merge into the primary HDU layer. Only utilized
        when `config.save_mode` is set to ``"standard"``.
    """
    logger.debug(f"Writing FITS: {output_file} (mode={config.save_mode})")

    image = normalize_image(fits_image.data)
    image_header = fits_image.header

    # ------------------------------------------------------------------
    # Remove structural FITS keywords that will be regenerated.
    # ------------------------------------------------------------------
    clean_header = image_header.copy()
    for key in ("BITPIX", "NAXIS", "NAXIS1", "NAXIS2", "BSCALE", "BZERO"):
        clean_header.pop(key, None)

    # ------------------------------------------------------------------
    # Prepare integer fits_image
    # ------------------------------------------------------------------
    tmp_hdu = fits.ImageHDU(data=image)

    if config.use_full_dynamic_range:
        tmp_hdu.scale(type=config.target_type, option="minmax")
    else:
        info = np.iinfo(np.dtype(config.target_type))
        dynamic_bzero = float(abs(info.min))
        dynamic_bscale = 1.0
        tmp_hdu.scale(type=config.target_type, option="old", bscale=dynamic_bscale, bzero=dynamic_bzero)

    image_data = tmp_hdu.data.astype(config.target_type, copy=False)
    bscale = tmp_hdu.header.get("BSCALE", 1.0)  # not set if 1.0
    bzero = tmp_hdu.header.get("BZERO", 0.0)  # not set if 0.0

    # ------------------------------------------------------------------
    # Build HDU list
    # ------------------------------------------------------------------
    if config.save_mode == "standard":
        primary_hdu = fits.PrimaryHDU()

        if primary_header is not None:
            primary_hdu.header.update(primary_header)

        ext_name = image_header.get("EXTNAME", "IMAGE")

        if config.compressed:
            image_hdu = fits.CompImageHDU(
                image_data,
                header=clean_header,
                name=ext_name,
                compression_type="RICE_1",
            )
        else:
            image_hdu = fits.ImageHDU(
                image_data,
                header=clean_header,
                name=ext_name,
            )

        image_hdu.header.set(
            "BSCALE", bscale,
            "Scale factor for data reconstruction",
        )
        image_hdu.header.set(
            "BZERO", bzero,
            "Offset for data reconstruction",
        )

        hdul = fits.HDUList([primary_hdu, image_hdu])

    elif config.save_mode == "flat":
        primary_hdu = fits.PrimaryHDU(
            data=image_data,
            header=clean_header,
        )

        primary_hdu.header.set(
            "BSCALE", bscale,
            "Scale factor for data reconstruction",
        )
        primary_hdu.header.set(
            "BZERO", bzero,
            "Offset for data reconstruction",
        )

        hdul = fits.HDUList([primary_hdu])

    else:
        raise ValueError(f"Unknown FITS save mode: {config.save_mode!r}")

    # ------------------------------------------------------------------
    # Checksums
    # ------------------------------------------------------------------
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    targets = hdul[1:] if len(hdul) > 1 else hdul

    for hdu in targets:
        hdu.header.add_history(f"Written on {now}Z (UTC)")
        hdu.add_checksum()
        hdu.add_datasum()

    # ------------------------------------------------------------------
    # Write file
    # ------------------------------------------------------------------
    output_file.ensure_parent()

    wait_for_resources(
        min_mem_gb=2.0,
        min_idle_cores=1.0,
        poll_interval=10.0,
    )

    hdul.writeto(str(output_file), overwrite=config.overwrite)

    output_file.secure()

    logger.info(f"FITS written: {output_file}")
