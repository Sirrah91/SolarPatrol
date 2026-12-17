import numpy as np


def compute_max_target_shape(
        original_shape: tuple[int, int],
        radius_px: float,
        margin_px: int = 0,
        square: bool = True,
) -> tuple[int, int]:
    """
    Worst-case target shape guaranteeing no clipping.

    Uses the tight "whole disk inside frame" bound per axis where the disk
    actually fits (2*radius <= that axis's length); falls back to the weaker
    "only center inside frame" bound on any axis where it doesn't (disk wider
    than the frame along that axis, so full-disk visibility is geometrically
    impossible there regardless of centering).

    Parameters
    ----------
    original_shape
        (rows, cols) of the untouched input frames (assumption: constant across the run).
    radius_px
        Solar radius in pixels (assumption: constant across the observation set).
    margin_px
        Extra safety padding per axis, to absorb rounding error in centroid
        detection or radius estimation.
    square
        If True, return a square shape sized to the larger of the two
        axis-wise worst-case dimensions.

    Returns
    -------
    (target_rows, target_cols)
    """
    r = radius_px

    def axis_target(length: int) -> float:
        if 2 * r <= length:
            return 2 * length - 1 - 2 * r   # full disk fits: tight bound
        return 2 * length - 1                # disk wider than frame: fall back

    rows, cols = original_shape
    target_rows = int(np.ceil(axis_target(rows))) + 2 * margin_px
    target_cols = int(np.ceil(axis_target(cols))) + 2 * margin_px

    if square:
        size = max(target_rows, target_cols)
        return size, size

    return target_rows, target_cols
