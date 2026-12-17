"""Geometric Models"""
from functools import cached_property
from typing import Self, Generic
from datetime import datetime

import numpy as np

from src.core.decorators import dataclass_model
from src.core.image import compute_peak_intensity
from src.core.models import Serializable
from src.core.types import AnySolarArray, ImageMask, CoordinateTuple, CalibratedFrame


@dataclass_model
class Circle(Serializable):
    row_center: float
    col_center: float
    radius: float

    @property
    def diameter(self) -> float:
        return 2.0 * self.radius

    @property
    def area(self) -> float:
        return np.pi * self.radius ** 2

    @property
    def center(self) -> CoordinateTuple:
        """``(row_center, col_center)``  consistent form for mask/transform call sites."""
        return self.row_center, self.col_center

    def disk_mask(self, shape: tuple[int, int], factor: float = 1.0) -> ImageMask:
        """
        Boolean disk mask on a canvas of *shape*.

        Parameters
        ----------
        shape : tuple[int, int]
            Output canvas ``(rows, cols)``.
        factor : float, optional
            Radius multiplier.  ``> 1`` expands the boundary (e.g. ``1.01``
            to fully include limb pixels).

        Returns
        -------
        ImageMask
            Boolean array, ``True`` inside the disk.
        """
        h, w = shape
        y, x = np.ogrid[:h, :w]
        return (
            (y - self.row_center) ** 2 + (x - self.col_center) ** 2
            <= (self.radius * factor) ** 2
        )

    def scale(self, factor: float) -> Self:
        """Return a new Circle with the same centre but scaled radius."""
        return type(self)(
            row_center=self.row_center,
            col_center=self.col_center,
            radius=self.radius * factor,
        )


@dataclass_model
class CircleFit(Serializable):
    circle: Circle
    method: str

    # ------------------------------------------------------------------
    # Delegations  avoid .circle. double-dereference at call sites
    # ------------------------------------------------------------------

    @property
    def row_center(self) -> float:
        return self.circle.row_center

    @property
    def col_center(self) -> float:
        return self.circle.col_center

    @property
    def radius(self) -> float:
        return self.circle.radius

    @property
    def center(self) -> CoordinateTuple:
        return self.circle.center


@dataclass_model
class ImageRegistrationResult(Serializable, Generic[AnySolarArray]):
    aligned: AnySolarArray
    shift_row: float
    shift_col: float

    @property
    def shift_magnitude(self) -> float:
        """Total pixel displacement ``sqrt(shift_row^2 + shift_col^2)``."""
        return float(np.hypot(self.shift_row, self.shift_col))

    @property
    def shift_tuple(self) -> CoordinateTuple:
        """``(shift_row, shift_col)``  ready to pass to ``np.roll`` etc."""
        return self.shift_row, self.shift_col


@dataclass_model
class SolarDisk(Serializable, Generic[AnySolarArray]):
    """Solar disk detection result: background-cleaned fits_image + fitted circle."""
    data: AnySolarArray
    fit: CircleFit

    @cached_property
    def peak_intensity(self) -> float:
        """Robust 99.5th percentile intensity baseline of the fits_image."""
        return compute_peak_intensity(self.data)

    @property
    def circle(self) -> Circle:
        """Shortcut for ``self.fit.circle``."""
        return self.fit.circle

    def circular_mask(self, *, factor: float = 1.01) -> ImageMask:
        """
        Returns a perfect geometric circular mask based on the analytical fit.
        Ideal for hard spatial clipping or dividing disk/off-disk zones.
        """
        return self.fit.circle.disk_mask(self.data.shape, factor=factor)

    def photosphere_mask(self, *, otsu_factor: float) -> ImageMask:
        """
        Returns the raw pixel threshold mask mapping the bright solar surface core.
        Useful for running spatial sharpness metrics inside the true solar surface area.
        """
        from src.masks.disk import photosphere_segmentation_mask
        return photosphere_segmentation_mask(self.data, otsu_factor=otsu_factor)

    def atmosphere_mask(self, *, max_factor: float) -> ImageMask:
        """
        Returns the wide intensity threshold mask encompassing prominences and flares.
        Useful for measuring exposure metrics or checking sky cloud interference near the limbs.
        """
        from src.masks.disk import prominence_inclusive_mask
        return prominence_inclusive_mask(self.data, max_factor=max_factor)


@dataclass_model
class CenteredImage(Serializable, Generic[AnySolarArray]):
    data: AnySolarArray
    row_center: float
    col_center: float

    @property
    def center(self) -> CoordinateTuple:
        """``(row_center, col_center)``  consistent with :attr:`Circle.center`."""
        return self.row_center, self.col_center


@dataclass_model
class CenteredFrame(Serializable, Generic[AnySolarArray]):
    frame: CalibratedFrame
    row_center: float
    col_center: float

    @property
    def data(self) -> AnySolarArray:
        """Access the centered fits_image matrix."""
        return self.frame.data

    @property
    def time(self) -> datetime:
        """Access the original immutable observation timestamp."""
        return self.frame.time

    @property
    def center(self) -> CoordinateTuple:
        """``(row_center, col_center)``  consistent with :attr:`Circle.center`."""
        return self.row_center, self.col_center


@dataclass_model
class ImageGeometry(Serializable):
    """Pure fits_image-plane geometry."""
    disk: Circle
    target_shape: tuple[int, int]
    pixel_scale_arcsec: float

    # ------------------------------------------------------------------
    # Basic geometry
    # ------------------------------------------------------------------

    @property
    def center_row(self) -> float:
        return self.disk.row_center

    @property
    def center_col(self) -> float:
        return self.disk.col_center

    @property
    def image_center(self) -> tuple[float, float]:
        ny, nx = self.target_shape
        return ny / 2.0, nx / 2.0

    @property
    def radius_px(self) -> float:
        return self.disk.radius

    # ------------------------------------------------------------------
    # FITS/WCS convenience (still geometry-level, not WCS)
    # ------------------------------------------------------------------

    @property
    def crpix1(self) -> float:
        """
        FITS CRPIX1 (1-based column index of disk centre).
        """
        return self.center_col + 1.0

    @property
    def crpix2(self) -> float:
        """
        FITS CRPIX2 (1-based row index of disk centre).
        """
        return self.center_row + 1.0

    @property
    def crval1(self) -> float:
        return 0.0

    @property
    def crval2(self) -> float:
        return 0.0

    @property
    def cdelt1(self) -> float:
        return self.pixel_scale_arcsec

    @property
    def cdelt2(self) -> float:
        return self.pixel_scale_arcsec
