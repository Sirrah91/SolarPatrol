import numpy as np
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

from src.io.fits import read_fits
from src.core.constants import MAX_WORKERS_DEFAULT
from src.core.image import compute_peak_intensity
from src.core.logging import get_logger
from src.core.resources import adjust_workers_for_resources
from src.core.types import AnySolarArray

logger = get_logger("visual.scaling")


def _compute_file_minmax(args: tuple[Path, float]) -> tuple[float, float]:
    fname, q = args
    data = read_fits(fname).data
    return float(np.nanmin(data)), compute_peak_intensity(data, q=q)


def compute_global_minmax(
        filenames: list[Path],
        *,
        saturate_percentile: float = 100.0,
        max_workers: int = MAX_WORKERS_DEFAULT,
) -> tuple[float, float]:
    _max_workers = adjust_workers_for_resources(
        requested=max_workers, mem_per_worker_gb=0.3, reserve_cores=1.0,
    )
    with ThreadPoolExecutor(max_workers=_max_workers) as pool:
        results = list(tqdm(
            pool.map(_compute_file_minmax, [(f, saturate_percentile) for f in filenames]),
            total=len(filenames),
            desc="Computing global min/max",
        ))
    return min(r[0] for r in results), max(r[1] for r in results)


def normalize_frame(
        image: AnySolarArray,
        global_min: float | None = None,
        global_max: float | None = None,
) -> AnySolarArray:
    """
    Normalise a 2D array to an 8-bit grayscale fits_image.
    """
    if global_min is None:
        global_min = np.nanmin(image)
    if global_max is None:
        global_max = np.nanmax(image)

    range_val = global_max - global_min
    if range_val == 0.0:
        norm = np.zeros_like(image)
    else:
        norm = (image - global_min) / range_val

    frame = np.flipud(np.clip(norm * 255, 0, 255)).astype(np.uint8)
    return frame
