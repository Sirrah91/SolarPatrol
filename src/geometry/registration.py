"""Image registration utilities."""
import numpy as np
from scipy.ndimage import fourier_shift
from skimage.registration import phase_cross_correlation

from src.core.logging import get_logger
from src.core.types import AnySolarArray, ProcessedImageArray, ImageMask
from src.geometry.models import ImageRegistrationResult

logger = get_logger("geometry.registration")


def image_registration(
        moving_image: AnySolarArray,
        reference_image: AnySolarArray,
        *,
        moving_mask: ImageMask | None = None,
        reference_mask: ImageMask | None = None,
) -> ImageRegistrationResult[ProcessedImageArray]:
    """Align moving_image to reference_image via phase cross-correlation."""

    def _safe_norm(im: AnySolarArray) -> AnySolarArray:
        max_val = np.nanmax(im)
        if np.isfinite(max_val) and max_val != 0.0:
            return (im / max_val).astype(np.float64)
        return np.zeros_like(im, dtype=np.float64)

    ref_norm = _safe_norm(reference_image)
    mov_norm = _safe_norm(moving_image)

    shift, _, _ = phase_cross_correlation(
        reference_image=ref_norm,
        moving_image=mov_norm,
        reference_mask=reference_mask,
        moving_mask=moving_mask,
        upsample_factor=10,
    )

    logger.debug(f"Registration shift: {shift}")
    aligned = np.real(np.fft.ifft2(fourier_shift(np.fft.fft2(moving_image), shift)))

    return ImageRegistrationResult(
        aligned=aligned,
        shift_row=float(shift[0]),
        shift_col=float(shift[1]),
    )
