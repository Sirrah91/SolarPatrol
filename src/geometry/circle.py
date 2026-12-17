"""Circle fitting for solar disk detection."""
import numpy as np
from skimage import measure

from src.core.logging import get_logger
from src.core.types import ImageMask
from src.geometry.models import CircleFit, Circle
from src.masks.geometry import contour_mask

logger = get_logger("geometry.circle")

# Expected solar disk radius range in arcseconds. Used to validate fit results.
# The Sun's apparent radius is ~960 arcsec depending on Earth's orbital position.
_RADIUS_MIN_ARCSEC: float = 860.0
_RADIUS_MAX_ARCSEC: float = 1060.0
_CLOUD_FILTER_BUFFER_ARCSEC: float = 50.0


def compute_circle_properties(
        binary_image: ImageMask,
        *,
        pixel_scale_arcsec: float,
        max_center_drift_arcsec: float = 150.0,
        use_fast_algorithms: bool = False,
) -> CircleFit:
    """
    Fit a circle to a segmented solar-disk mask using physical arcsecond criteria.

    Parameters
    ----------
    binary_image : ImageMask
        2-D boolean fits_image of the *filled* disk (e.g. the photosphere mask)
        not just its boundary. Using the full mask is what makes the center-of-mass
        estimate stable even when the boundary itself is scattered/noisy (e.g. cloud
        coma); the edge needed for the geometric fit is derived internally.
    pixel_scale_arcsec : float
        The instrument's pixel scale conversion factor (arcsec / pixel).
    max_center_drift_arcsec : float, optional
        Maximum allowed distance between the center of mass and fitted center in arcseconds.
    use_fast_algorithms : bool, optional
        ``True`` → least-squares fit (fast, less robust).
        ``False`` → RANSAC fit (slower, robust to outliers).

    Returns
    -------
    CircleFit
        Fitted circle with centre in ``(row_center, col_center)`` order (still in pixels).
        Falls back to moment-based estimation if fitting fails or the
        result lies outside physical boundaries.
    """
    # 1. Center of mass from the FULL mask  stable even when the boundary is scattered.
    com_row, com_col = _compute_center_of_mass(binary_image)

    # 2. Edge pixels are only needed for the geometric fit itself.
    edge_coords_row_col = np.column_stack(np.nonzero(contour_mask(binary_image)))

    nr, nc = binary_image.shape
    on_frame = (
            (edge_coords_row_col[:, 0] == 0)
            | (edge_coords_row_col[:, 0] == nr - 1)
            | (edge_coords_row_col[:, 1] == 0)
            | (edge_coords_row_col[:, 1] == nc - 1)
    )
    edge_coords_row_col = edge_coords_row_col[~on_frame]

    distances_from_com_px = np.hypot(
        edge_coords_row_col[:, 0] - com_row,
        edge_coords_row_col[:, 1] - com_col,
    )

    # 3. Filter out edge pixels that are structurally impossible (e.g. cloud coma).
    #    This also naturally covers the "too few edge pixels at all" case, since
    #    filtering can only shrink the array further.
    distances_from_com_arcsec = distances_from_com_px * pixel_scale_arcsec
    valid_edge_mask = (
            (distances_from_com_arcsec >= (_RADIUS_MIN_ARCSEC - _CLOUD_FILTER_BUFFER_ARCSEC)) &
            (distances_from_com_arcsec <= (_RADIUS_MAX_ARCSEC + _CLOUD_FILTER_BUFFER_ARCSEC))
    )
    filtered_coords_row_col = edge_coords_row_col[valid_edge_mask]

    if len(filtered_coords_row_col) < 3:
        logger.warning("Too few valid edge pixels for circle fitting; using moment fallback.")
        return _fallback(
            binary_image,
            com=(com_row, com_col),
            edge_coords_row_col=edge_coords_row_col,
            distances_from_com_px=distances_from_com_px,
        )

    # 4. Perform the geometric fit (pixel coordinates, column-row / x-y order).
    coords_col_row = filtered_coords_row_col[:, ::-1]
    fit = _least_squares(coords_col_row) if use_fast_algorithms else _ransac(coords_col_row)

    # 5. Validate against the CoM anchor and physical solar-radius limits.
    fit = _validate_fit(fit, com_row, com_col, pixel_scale_arcsec, max_center_drift_arcsec)

    if fit is None:
        logger.warning("Circle fit result unreliable; using moment fallback.")
        fit = _fallback(
            binary_image,
            com=(com_row, com_col),
            edge_coords_row_col=edge_coords_row_col,
            distances_from_com_px=distances_from_com_px,
        )

    logger.debug(
        "Circle fit (%s): row=%.2f px, col=%.2f px, radius=%.2f arcsec (%.2f px)",
        fit.method, fit.row_center, fit.col_center,
        fit.radius * pixel_scale_arcsec, fit.radius,
    )

    return fit


def _compute_center_of_mass(binary_image: ImageMask) -> tuple[float, float]:
    """Calculate the first-order raw fits_image moment (center of mass), in pixel coords."""
    if not binary_image.any():
        row_center = (binary_image.shape[0] - 1) / 2.0
        col_center = (binary_image.shape[1] - 1) / 2.0
        return row_center, col_center

    m = measure.moments(binary_image.astype(float), order=1)
    row_center = m[1, 0] / m[0, 0]
    col_center = m[0, 1] / m[0, 0]
    return float(row_center), float(col_center)


def _validate_fit(
        fit: CircleFit | None,
        com_row: float,
        com_col: float,
        pixel_scale_arcsec: float,
        max_center_drift_arcsec: float,
) -> CircleFit | None:
    """Reject a fit whose center drifted too far from the CoM, or whose radius is unphysical."""
    if fit is None:
        return None

    drift_px = np.hypot(fit.row_center - com_row, fit.col_center - com_col)
    drift_arcsec = drift_px * pixel_scale_arcsec
    if drift_arcsec > max_center_drift_arcsec:
        logger.warning(
            "Fitted center drifted %.1f arcsec (%.1f px) from CoM due to cloud coma! Invalidating fit.",
            drift_arcsec, drift_px,
        )
        return None

    fit_radius_arcsec = fit.radius * pixel_scale_arcsec
    if not (_RADIUS_MIN_ARCSEC <= fit_radius_arcsec <= _RADIUS_MAX_ARCSEC):
        logger.warning(
            "Circle fit radius (%.1f arcsec) outside limits [%.1f, %.1f]; invalidating fit.",
            fit_radius_arcsec, _RADIUS_MIN_ARCSEC, _RADIUS_MAX_ARCSEC,
        )
        return None

    return fit


def _ransac(coords_col_row: np.ndarray) -> CircleFit | None:
    """Robust RANSAC-based circle fit."""
    logger.debug("Using RANSAC to fit circle.")
    try:
        model, _ = measure.ransac(
            coords_col_row,
            measure.CircleModel,
            min_samples=3,
            residual_threshold=20,
            max_trials=1000,
            rng=42,
        )

        if model is None:
            return None

        if model.center is None or model.radius is None:
            return None

        col_center, row_center = model.center
        radius = model.radius

        return CircleFit(
            circle=Circle(row_center=float(row_center), col_center=float(col_center), radius=radius),
            method="ransac",
        )
    except Exception as exc:
        logger.warning("RANSAC circle fit failed: %s", exc)
    return None


def _least_squares(coords_col_row: np.ndarray) -> CircleFit | None:
    """Fast least-squares circle fit."""
    logger.debug("Using least-squares to fit circle.")
    try:
        model = measure.CircleModel()
        if model.estimate(coords_col_row) and model.params is not None:
            col_center, row_center, radius = model.params
            return CircleFit(
                circle=Circle(row_center=float(row_center), col_center=float(col_center), radius=radius),
                method="least_squares",
            )
    except Exception as exc:
        logger.warning("Least-squares circle fit failed: %s", exc)
    return None


def _fallback(
        binary_image: ImageMask,
        *,
        com: tuple[float, float] | None = None,
        edge_coords_row_col: np.ndarray | None = None,
        distances_from_com_px: np.ndarray | None = None,
) -> CircleFit:
    """
    Moment-based centre + median-radius fallback.

    Self-sufficient given just `binary_image`  derives its own CoM and edge
    pixels from the mask. Callers that already have these (e.g.
    `compute_circle_properties`) can pass them in to skip the recompute.
    """
    logger.debug("Using fits_image moments as circle-fit fallback.")

    row_center, col_center = com if com is not None else _compute_center_of_mass(binary_image)

    if edge_coords_row_col is None:
        edge_coords_row_col = np.column_stack(np.nonzero(contour_mask(binary_image)))

    if edge_coords_row_col.size == 0:
        return CircleFit(
            circle=Circle(row_center=row_center, col_center=col_center, radius=0.0),
            method="frame_center",  # Pinpoints exact edge case where no data existed
        )

    if distances_from_com_px is None:
        distances_from_com_px = np.hypot(
            edge_coords_row_col[:, 0] - row_center,
            edge_coords_row_col[:, 1] - col_center,
        )
    radius = float(np.median(distances_from_com_px))

    return CircleFit(
        circle=Circle(row_center=row_center, col_center=col_center, radius=radius),
        method="center_of_mass",
    )
