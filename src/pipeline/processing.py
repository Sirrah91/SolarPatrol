"""Single-Group Processing."""
from datetime import datetime
from astropy.io import fits

from src.calibration.models import Calibration
from src.calibration.sequence import (
    apply_photometric_calibration,
    apply_background_masking,
    apply_geometric_derotation,
    apply_limb_darkening_correction,
)
from src.clouds.persistence import CloudFileAppender
from src.config.solar_patrol import SolarPatrolConfig
from src.core.image import normalize_image
from src.core.logging import get_logger
from src.core.types import ProcessedImageArray, RawFrame, CalibratedFrame, ProcessedFrame
from src.core.decorators import safe_call
from src.events.flare_phase import find_sol_ids_for_time
from src.events.models import HEKLoadResult
from src.geometry.models import Circle, CenteredFrame, ImageGeometry
from src.geometry.transforms import shift_to_center_and_pad
from src.io.fits import write_fits
from src.io.headers.assembly import assemble_final_fits_header
from src.io.headers.context import FITSContext
from src.io.headers.readers import get_exposure
from src.io.headers.utils import (
    header_history,
    add_history_to_header,
)
from src.io.utils import data_origin
from src.io.models import FitsImage
from src.masks.constants import OTSU_FACTORS_FOR_CENTER_DEFAULT
from src.paths.output import OutputDirectories
from src.pipeline.exceptions import StopProcessingError, ManualTimeSelectionError
from src.pipeline.models import ProcessGroupResult
from src.pipeline.timing import PipelineTimer, timed_section
from src.quality.ranking import select_best_image
from src.solar.disk import locate_solar_disk
from src.solar.calculations.ephemeris import get_solar_ephemeris
from src.solar.models.observation import SolarObservation
from src.solar.models.observer import SolarObserverGeometry
from src.time.extraction import get_observation_times
from src.time.formatting import format_datetime_to_order
from src.visual.preview import create_preview_image
from src.grouping.models import FlareGroup

logger = get_logger("pipeline.processing")


@safe_call(default=None, logger=logger)
def process_single_group(
        group: FlareGroup,
        config: SolarPatrolConfig,
        output_dirs: OutputDirectories,
        calibration: Calibration,
        hek_result: HEKLoadResult,
        inputs_header: fits.Header,
        *,
        cloud_appender: CloudFileAppender | None = None,
        timer: PipelineTimer | None = None,
) -> ProcessGroupResult | None:
    """
    Process one time group: select best fits_image → calibrate → detect disk →
    build header → apply LD → save JPEG + FITS.

    Returns
    -------
    ProcessGroupResult
        On success.
    None
        No fits_image passed quality gates  outer loop should ``continue``.

    Raises
    ------
    StopProcessingError
        User requested an early stop in interactive (SWESNET) mode.
        Outer loop should ``break``.
    ManualTimeSelectionError
        User requested an early stop in interactive (SWESNET) mode.
        Outer loop should change the timing.
    """
    with timed_section(timer, "ranking", count=len(group)):
        # Phase 1: select best fits_image  only paths needed, no time information
        selected = select_best_image(
            group.as_file_times(),
            config=config,
            cloud_appender=cloud_appender,
        )

    if selected is None:
        logger.info("No valid fits_image in group - skipping.")
        return None

    # --- Observation time (parsed from winning header, fallback to previous estimate) ---
    datetime_obj: datetime | None = get_observation_times([selected.path], use_fast_algorithms=False)[0]
    if datetime_obj is None:
        logger.warning("DATE-OBS missing from header; using previously determined time.")
        datetime_obj = datetime.utcfromtimestamp(group.times[selected.quality.index])

    exposure = get_exposure(selected.header)

    raw_frame = RawFrame(data=selected.data, time=datetime_obj)

    # --- SOL identifiers ---
    sol_ids = find_sol_ids_for_time(raw_frame.time, hek_result.events)

    # --- Output paths (OutputFile via OutputDirectory.__truediv__) ---
    stem      = f"{config.observation.instrument.code}_l0_{format_datetime_to_order(raw_frame.time, order=-3, dt_fmt='%Y%m%d_%H%M%S')}"
    fits_file = output_dirs.fits / f"{stem}.fits"
    jpg_file  = output_dirs.jpg  / f"{stem}.jpg"

    # =========================================================================
    # PHASE 1: Instrumental Core & Circle Geometry Fitting
    # =========================================================================

    with timed_section(timer, "photometric"):
        # 1. Pure Instrumental Corrections (Dark & Flat on the sensor grid)
        calibrated_frame = apply_photometric_calibration(
            frame=raw_frame,
            calibration=calibration,
        )

        # 2. Fit geometry parameters on the unrotated, calibrated grid
        solar_disk = locate_solar_disk(
            image=calibrated_frame.data,
            pixel_scale_arcsec=config.observation.instrument.pixel_scale_arcsec,
            otsu_factor=config.mask.otsu_factor,
            otsu_factors_for_center=OTSU_FACTORS_FOR_CENTER_DEFAULT,
            use_fast_algorithms=config.use_fast_algorithms,
        )

    if config.calibration.background_value is not None:
        with timed_section(timer, "background"):
            masked_image = apply_background_masking(
                solar_disk=solar_disk,
                background_value=config.calibration.background_value,
                config=config.mask,
                use_fast_algorithms=config.use_fast_algorithms,
            )
    else:
        masked_image = solar_disk.data

    # =========================================================================
    # PHASE 2: Spatial Transformations (Pure Geometry Tracking)
    # =========================================================================

    with timed_section(timer, "centering"):
        # 1. Shift to Center and Pad (Returns a CenteredImage carrying its center properties)
        centered_image = shift_to_center_and_pad(
            image=masked_image,
            row_center=solar_disk.circle.row_center,
            col_center=solar_disk.circle.col_center,
            target_shape=config.target_shape,
            fill_value=calibration.fill_value,
        )

        centered_frame = CenteredFrame(
            frame=CalibratedFrame(data=centered_image.data, time=calibrated_frame.time),
            row_center=centered_image.row_center,
            col_center=centered_image.col_center,
        )

    # 2. Derotation (Pivots around the newly aligned center)
    if calibration.apply_derotation:
        with timed_section(timer, "rotation"):
            processed_frame = apply_geometric_derotation(
                centered_frame=centered_frame,
                fill_value=calibration.fill_value,
            )
    else:
        processed_frame = ProcessedFrame(data=centered_frame.data, time=centered_frame.time)

    # =========================================================================
    # PHASE 3: True WCS Header Generation & Post-Photometric Corrections
    # =========================================================================

    with timed_section(timer, "metadata"):
        geometry = ImageGeometry(
            disk=Circle(
                row_center=centered_frame.row_center,
                col_center=centered_frame.col_center,
                radius=solar_disk.circle.radius,
            ),
            pixel_scale_arcsec=config.observation.instrument.pixel_scale_arcsec,
            target_shape=config.target_shape,
        )

        ephemeris = get_solar_ephemeris(
            processed_frame.time,
            use_fast_algorithms=config.use_fast_algorithms,
        )

        observer = SolarObserverGeometry(
            observatory=config.observation.observatory,
            obstime=processed_frame.time,
        )

        observation = SolarObservation(
            ephemeris=ephemeris,
            observer=observer,
            geometry=geometry,
            instrument=config.observation.instrument,
            exposure=exposure,
        )

        context = FITSContext(
            output_file=fits_file,
            input_file=selected.path,
            original_header=selected.header,
            derotated=config.calibration.apply_derotation,
            extname_index=1,
            observation_program="Solar Patrol",
            object_name="SUN",
            data_type="white_light" if config.observation.instrument.wavelength.name.lower() == "white light" else "narrow_band",
            polarimetric=False,
            btype="Intensity",
            bunit="COUNTS",
            waveref="air",
            blank=-9999,
            solarnet_minimum=0.5,
            hmi_compatibility=True,
            hinode_compatibility=True
        )

        header = assemble_final_fits_header(
            observation=observation,
            context=context,
            sol_ids=sol_ids,
            header_update_json=config.header_update_json
        )

        image_history = header_history(
            calibration=config.calibration,
            origin=data_origin(selected.header),
            use_fast_algorithms=config.use_fast_algorithms,
            hek_provider=hek_result.provider,
        )

        header = add_history_to_header(header, history=image_history)

        fits_image = FitsImage(data=processed_frame.data, header=header)

    # Final Step: Apply Limb-Darkening with the fully populated, correct WCS keywords
    if calibration.apply_ld_correction:
        with timed_section(timer, "limb_darkening"):
            final_image = apply_limb_darkening_correction(
                fits_image=fits_image,
                wavelength=config.observation.instrument.wavelength,
                disk=geometry.disk,
                use_fast_algorithms=config.use_fast_algorithms,
                max_factor=config.mask.max_factor,
            )
    else:
        final_image = fits_image

    final_image = FitsImage[ProcessedImageArray](
        data=normalize_image(final_image.data),
        header=header,
    )

    with timed_section(timer, "preview fits_image"):
        # --- Create JPEG preview ---
        result_jpg = create_preview_image(
            output_file=jpg_file,
            fits_image=final_image,
            config=config.figure,
            observatory=config.observation.observatory,
            instrument=config.observation.instrument,
            interactive=(config.mode == "swesnet"),
            timer=timer,
        )

    # None  → user skipped this fits_image (swesnet) → continue to next group
    # BREAK → user wants to stop all processing  → raise StopProcessingError
    # S → user wants to change processing time  → raise StopProcessingError
    if result_jpg is None:
        logger.info("Preview skipped by user.")
        return None

    if isinstance(result_jpg, str) and result_jpg == "BREAK":
        logger.info("User requested BREAK - stopping pipeline.")
        raise StopProcessingError()

    if result_jpg == "S":
        logger.info("User requested manual time selection.")
        raise ManualTimeSelectionError()

    with timed_section(timer, "fits saving"):
        # --- Save FITS ---
        write_fits(
            output_file=fits_file,
            fits_image=final_image,
            config=config.fits_format,
            primary_header=inputs_header,
        )

    return ProcessGroupResult(
        fits_file=fits_file,
        jpg_file=jpg_file,
        obs_time=datetime_obj,
        quality_score=selected.score,
        cloud_score=selected.clouds,
    )
