"""Solar Map Visualisation."""
from copy import deepcopy

import astropy.units as u
import numpy as np
import sunpy.map
from astropy.io import fits
from astropy.coordinates import SkyCoord
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from skimage.transform import resize

from src.calibration.transformation import derot_image
from src.config.figure import FigureConfig
from src.core.logging import get_logger
from src.core.types import AnySolarArray
from src.io.headers.utils import reset_rotation
from src.io.models import FitsImage
from src.solar.constants import RSUN_REF_ANGULAR
from src.time.formatting import format_datetime_to_order

logger = get_logger("visual.solar_map")


def _resample_data_and_header(
        image: AnySolarArray,
        header: fits.Header,
        *,
        max_dim: int,
) -> tuple[AnySolarArray, fits.Header]:
    """
    Downsample ``data`` to ``max_dim`` on its longest edge and rescale the
    corresponding WCS keys in ``header`` in place.
    """
    ny, nx = image.shape
    current_max = max(ny, nx)
    if current_max <= max_dim:
        return image, header

    nominal_scale = max_dim / current_max
    new_nx = max(1, round(nx * nominal_scale))
    new_ny = max(1, round(ny * nominal_scale))

    # Use the *actual* per-axis scale implied by the rounded output shape, not the nominal scale_factor.
    scale_x = new_nx / nx
    scale_y = new_ny / ny

    image = resize(
        image,
        (new_ny, new_nx),
        order=1,
        mode="edge",
        anti_aliasing=True,
        preserve_range=True,
    ).astype(image.dtype)

    header["NAXIS1"] = new_nx
    header["NAXIS2"] = new_ny

    if "CRPIX1" in header:
        header["CRPIX1"] = header["CRPIX1"] * scale_x
    if "CRPIX2" in header:
        header["CRPIX2"] = header["CRPIX2"] * scale_y

    if "CDELT1" in header:
        header["CDELT1"] = header["CDELT1"] / scale_x
    if "CDELT2" in header:
        header["CDELT2"] = header["CDELT2"] / scale_y

    # Defensive: CD-matrix convention, if used instead of CDELT + PC.
    if "CD1_1" in header:
        header["CD1_1"] = header["CD1_1"] / scale_x
    if "CD1_2" in header:
        header["CD1_2"] = header["CD1_2"] / scale_y
    if "CD2_1" in header:
        header["CD2_1"] = header["CD2_1"] / scale_x
    if "CD2_2" in header:
        header["CD2_2"] = header["CD2_2"] / scale_y

    return image, header


def setup_sunpy_axes(
        fits_image: FitsImage[AnySolarArray],
        *,
        config: FigureConfig,
        title_suffix: str = "",
) -> tuple[Figure, Axes, sunpy.map.Map]:
    """
    Set up a SunPy map with standard axes, labels, and N/S/E/W annotations.

    Parameters
    ----------
    fits_image : FitsImage
        Source fits_image and header.
    config : FigureConfig
        Figure configuration file.
    title_suffix : str, optional
        Prepended to the observation timestamp in the title.

    Returns
    -------
    fig, ax, my_map : Figure, Axes, sunpy.map.Map
    """
    header = deepcopy(fits_image.header)
    data = fits_image.data

    data, header = _resample_data_and_header(data, header, max_dim=config.max_preview_dim)

    if config.rotate_image:
        if "SOLAR_P0" in header:
            p_angle = header["SOLAR_P0"]
        elif all(k in header for k in ("PC1_2", "PC2_1")):
            p_angle = -np.rad2deg(
                np.arcsin(np.sqrt(-header["PC1_2"] * header["PC2_1"]))
            )
        else:
            p_angle = 0.0
        data = derot_image(data, angle=p_angle, fill_value=0.0)
        reset_rotation(header=header)

    if config.saturation_level is not None:
        data = np.clip(data, a_min=None, a_max=config.saturation_level)

    my_map = sunpy.map.Map((data, header))

    # Use the OO API + explicit Agg canvas rather than pyplot.figure().
    fig = Figure(figsize=config.figsize)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(projection=my_map)
    my_map.plot(axes=ax, interpolation="bilinear")
    ax.set_xlabel("Helioprojective Longitude (arcsec)")
    ax.set_ylabel("Helioprojective Latitude (arcsec)")

    try:
        disk_center = SkyCoord(0 * u.arcsec, 0 * u.arcsec, frame=my_map.coordinate_frame)
        # disk_center = my_map.reference_coordinate
        offset = RSUN_REF_ANGULAR + 150 * u.arcsec

        cardinal_points = {
            "N": SkyCoord(disk_center.Tx, disk_center.Ty + offset, frame=my_map.coordinate_frame),
            "S": SkyCoord(disk_center.Tx, disk_center.Ty - offset, frame=my_map.coordinate_frame),
            "W": SkyCoord(disk_center.Tx + offset, disk_center.Ty, frame=my_map.coordinate_frame),
            "E": SkyCoord(disk_center.Tx - offset, disk_center.Ty, frame=my_map.coordinate_frame),
        }
        p_label = header.get(
            "SOLAR_P0",
            -np.rad2deg(
                np.arcsin(np.sqrt(
                    -my_map.rotation_matrix[0, 1] * my_map.rotation_matrix[1, 0]
                ))
            ),
        )
        for label, coord in cardinal_points.items():
            px, py = my_map.wcs.world_to_pixel(coord)
            ax.text(
                px, py, label,
                color="white", ha="center", va="center",
                fontsize=14, fontweight="bold",
                rotation=p_label,
                transform=ax.transData,
            )
    except Exception:
        logger.debug("Cardinal point annotation failed", exc_info=True)

    formatted_date = format_datetime_to_order(my_map.date_start, order=-3, dt_fmt="%Y-%m-%d %H:%M:%S")
    ax.set_title(f"{title_suffix} {formatted_date} UTC", color="black")
    ax.grid(False)
    ax.set_aspect("equal")
    fig.subplots_adjust(left=0.12, right=0.95, top=0.92, bottom=0.12)

    return fig, ax, my_map
