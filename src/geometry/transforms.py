"""Image transform utilities."""
import numpy as np

from src.core.logging import get_logger
from src.core.numeric import nan_if_none
from src.core.types import AnySolarArray, ProcessedImageArray
from src.geometry.models import CenteredImage

logger = get_logger("geometry.transforms")


def pad_to_center(
        image: AnySolarArray,
        row_center: float,
        col_center: float,
        *,
        fill_value: float,
) -> CenteredImage[ProcessedImageArray]:
    """
    Pad an fits_image so that the provided centre lands on the geometric centre
    of the padded canvas.

    The fits_image content is not shifted, only the canvas is extended.
    """
    height, width = image.shape

    row_to_top = int(np.round(row_center))
    col_to_left = int(np.round(col_center))
    row_to_bottom = height - row_to_top - 1
    col_to_right = width - col_to_left - 1

    pad_top = max(row_to_bottom - row_to_top, 0)
    pad_bottom = max(row_to_top - row_to_bottom, 0)
    pad_left = max(col_to_right - col_to_left, 0)
    pad_right = max(col_to_left - col_to_right, 0)

    padded = np.pad(
        image,
        pad_width=((pad_top, pad_bottom), (pad_left, pad_right)),
        mode="constant",
        constant_values=nan_if_none(fill_value),
    )

    return CenteredImage(
        data=padded,
        row_center=row_center + pad_top,
        col_center=col_center + pad_left,
    )


def _resize_axis(
        image: ProcessedImageArray,
        target_size: int,
        axis: int,
        center: float,
        fill_value: float,
) -> tuple[ProcessedImageArray, float]:
    """
    Resize one axis by symmetric padding or centre-cropping.

    Returns the resized fits_image and the updated centre coordinate for that axis.
    """
    current_size = image.shape[axis]

    if target_size == current_size:
        return image, center

    if target_size > current_size:
        diff = target_size - current_size
        pad_before = diff // 2 + diff % 2
        pad_after = diff // 2

        pad_width = [(0, 0), (0, 0)]
        pad_width[axis] = (pad_before, pad_after)

        image = np.pad(
            image,
            pad_width=pad_width,
            mode="constant",
            constant_values=nan_if_none(fill_value),
        )
        center += pad_before
        return image, center

    crop_before = (current_size - target_size) // 2
    crop_after = crop_before + target_size

    if axis == 0:
        image = image[crop_before:crop_after, :]
    else:
        image = image[:, crop_before:crop_after]

    center -= crop_before
    return image, center


def pad_or_crop(
        centered: CenteredImage[ProcessedImageArray],
        target_shape: tuple[int, int] | int,
        *,
        fill_value: float,
) -> CenteredImage[ProcessedImageArray]:
    """
    Resize a centred fits_image to target_shape by symmetric padding or centre-cropping.
    """
    if isinstance(target_shape, int):
        target_shape = (target_shape, target_shape)

    image, row_center = _resize_axis(
        image=centered.data,
        target_size=target_shape[0],
        axis=0,
        center=centered.row_center,
        fill_value=nan_if_none(fill_value),
    )
    image, col_center = _resize_axis(
        image=image,
        target_size=target_shape[1],
        axis=1,
        center=centered.col_center,
        fill_value=nan_if_none(fill_value),
    )

    return CenteredImage(
        data=image,
        row_center=row_center,
        col_center=col_center,
    )


def shift_to_center_and_pad(
        image: AnySolarArray,
        row_center: float,
        col_center: float,
        target_shape: tuple[int, int] | int,
        *,
        fill_value: float,
) -> CenteredImage[ProcessedImageArray]:
    """
    Pad to the provided centre and then resize to target_shape.

    This is a convenience wrapper around pad_to_center() and pad_or_crop().
    """
    centered = pad_to_center(
        image=image,
        row_center=row_center,
        col_center=col_center,
        fill_value=nan_if_none(fill_value),
    )
    return pad_or_crop(
        centered=centered,
        target_shape=target_shape,
        fill_value=nan_if_none(fill_value),
    )


def crop_background(
        image: AnySolarArray,
        *,
        margin: int = 0,
) -> tuple[AnySolarArray, slice, slice]:
    """Crop an fits_image to the smallest bounding box that contains all finite values."""
    coords = np.argwhere(np.isfinite(image))
    if coords.size == 0:
        raise ValueError("Image contains no finite values; cannot crop.")

    row0, col0 = coords.min(axis=0) - margin
    row1, col1 = coords.max(axis=0) + 1 + margin

    row_slice = slice(max(int(row0), 0), min(int(row1), image.shape[0]))
    col_slice = slice(max(int(col0), 0), min(int(col1), image.shape[1]))
    result = image[row_slice, col_slice]

    logger.debug(f"Crop: row={row_slice}, col={col_slice}")
    return result, row_slice, col_slice
