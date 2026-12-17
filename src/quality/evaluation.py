"""Image Evaluation (Scoring)."""
from concurrent.futures import ThreadPoolExecutor

from src.clouds.analysis import analyse_cloud_image
from src.clouds.models import CloudAnalysis
from src.clouds.persistence import CloudFileAppender
from src.config.clouds import CloudConfig
from src.config.masks import MaskConfig
from src.config.solar_patrol import SolarPatrolConfig
from src.core.logging import get_logger
from src.core.resources import adjust_workers_for_resources
from src.core.types import SharpnessMethod
from src.grouping.models import FileTime
from src.io.fits import read_fits
from src.masks.disk import prominence_inclusive_mask, photosphere_segmentation_mask
from src.quality.models import ImageQuality
from src.quality.sharpness import image_sharpness
from src.solar.calculations.ephemeris import get_solar_ephemeris
from src.solar.models.instrument import Instrument

logger = get_logger("quality.evaluation")


def _score_image(
        index: int,
        file_time: FileTime,
        *,
        cloud_config: CloudConfig,
        mask_config: MaskConfig,
        instrument: Instrument,
        cloud_appender:   CloudFileAppender | None,
        sharpness_method: SharpnessMethod,
) -> ImageQuality | None:
    """
    Load, score, and evaluate one imagedesigned for concurrent thread pool workers.

    Extracts the fits_image matrix data, queries the solar ephemeris using the explicit
    observation timestamp to resolve expected solar disk scale boundaries, and evaluates
    the final structural quality profile.

    Returns ``None`` if the fits_image fails cloud assessment criteria or encounters critical I/O errors.
    """
    path, dt_obj = file_time.path, file_time.time

    try:
        data = read_fits(path).data
        mask_clouds = prominence_inclusive_mask(image=data, max_factor=mask_config.max_factor)

        analysis: CloudAnalysis | None = None

        # --------------------------------------------------------------
        # Step 1: Attempt Cache Retrieval via the Appender Context Gateway
        # --------------------------------------------------------------
        if cloud_config.use_cache and cloud_appender is not None:
            analysis = cloud_appender.lookup_analysis(path)
            if analysis is not None:
                logger.debug(f"Adopted cached cloud analysis record for: {path.name}")

        # --------------------------------------------------------------
        # Step 2: Fallback to Raw File Parsing & Pixel Computation
        # --------------------------------------------------------------
        if analysis is None:
            ephemeris = get_solar_ephemeris(dt_obj, use_fast_algorithms=True)

            analysis = analyse_cloud_image(
                image=data,
                pixel_scale_arcsec=instrument.pixel_scale_arcsec,
                theoretical_solar_radius_arcsec=ephemeris.radius.arcsec,
                mask=mask_clouds,
                max_factor=mask_config.max_factor,
                max_dark_threshold=cloud_config.max_dark,
                thresholds=instrument.cloud_thresholds
            )

            if cloud_appender is not None:
                cloud_appender.append_analysis(path, analysis)

        # --------------------------------------------------------------
        # Step 3: Filter Threshold Checks & Image Quality Finalization
        # --------------------------------------------------------------
        if analysis.is_cloudy(cloud_config.clouds_threshold):
            logger.debug(
                f"Discarded {path}: cloud score {analysis.score:.2f} > threshold {cloud_config.clouds_threshold:.2f}"
            )
            return None

        mask_sharpness = photosphere_segmentation_mask(image=data, otsu_factor=mask_config.otsu_factor)
        sharpness = image_sharpness(image=data, mask=mask_sharpness, method=sharpness_method)
        result    = ImageQuality.compute(
            index=index,
            path=path,
            sharpness=sharpness,
            clouds=analysis.score,
        )
        logger.debug(f"{path} {result.quality_summary}")
        return result

    except Exception as exc:
        logger.warning(f"Discarded {path}: {exc}")
        return None


def score_images(
        file_times: list[FileTime],
        *,
        config:           SolarPatrolConfig,
        cloud_appender:   CloudFileAppender | None = None,
) -> list[ImageQuality]:
    """
    Score all images in a group and return quality metrics for frames that pass.

    Each fits_image is loaded, assessed for cloud contamination, and evaluated for
    sharpness. Cloudy frames are discarded; the remainder are returned as
    :class:`ImageQuality` records ready for best-frame selection.

    Cloud assessment is attempted from cache first (via *cloud_appender*) and
    falls back to full pixel computation when no cached result is available.

    Parameters
    ----------
    file_times : list[FileTime]
        File-time pairs to score. Entries with ``time=None`` are skipped.
    config : SolarPatrolConfig
        Master pipeline configuration. Cloud detection reads from
        ``config.clouds`` and ``config.mask``; plate scale from
        ``config.instrument_code``; sharpness algorithm from
        ``config.sharpness_method``; parallelism from ``config.max_workers``.
    cloud_appender : CloudFileAppender or None, optional
        Cache gateway for cloud assessment results. When provided, previously
        computed scores are reused and new results are persisted. Pass
        ``None`` to disable caching entirely.

    Returns
    -------
    list[ImageQuality]
        Passing frames in original input order, with composite quality scores
        ready for :func:`~src.quality.ranking.select_best_image`.
        Empty if all frames were discarded or an empty list was supplied.
    """
    _max_workers = adjust_workers_for_resources(
        requested=config.max_workers, mem_per_worker_gb=0.3, reserve_cores=1.0,
    )

    def _call(args: tuple[int, FileTime]) -> ImageQuality | None:
        idx, ft = args
        return _score_image(
            idx, ft,
            cloud_config=config.clouds,
            mask_config=config.mask,
            instrument=config.observation.instrument,
            cloud_appender=cloud_appender,
            sharpness_method=config.sharpness_method,
        )

    with ThreadPoolExecutor(max_workers=_max_workers) as pool:
        results = list(pool.map(_call, enumerate(file_times)))

    passing = [r for r in results if r is not None]
    logger.debug(
        f"Scored {len(file_times)} images: {len(passing)} passed, {len(file_times) - len(passing)} rejected."
    )
    return passing
