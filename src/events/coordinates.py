import numpy as np

from src.core.types import CoordinateTuple


def tuple_coordinate_to_str(
        coordinate_tuple: CoordinateTuple,
) -> str:
    """
    Convert a coordinate tuple (latitude, longitude) into a solar coordinate string.

    Args:
        coordinate_tuple (CoordinateTuple): Tuple or array-like of (latitude, longitude).

    Returns:
        str: String representation in solar format (e.g., 'N25E15').
    """
    coordinate_tuple = np.array(np.round(coordinate_tuple), dtype=int)

    ns = f"N{coordinate_tuple[0]:02d}" if coordinate_tuple[0] >= 0. else f"S{-coordinate_tuple[0]:02d}"
    ew = f"W{coordinate_tuple[1]:02d}" if coordinate_tuple[1] >= 0. else f"E{-coordinate_tuple[1]:02d}"

    return f"{ns}{ew}"
