from src.geometry.units import arcsec_to_pixels
from src.solar.constants import RSUN_REF_ANGULAR


def scaled_reference_radius_px(arcsec_per_pixel: float, *, factor: float = 1.0) -> float:
    """Reference solar radius in pixels, scaled by `factor`, using the fixed
    reference angular size (not the true radius at any given observation time)."""
    return arcsec_to_pixels(RSUN_REF_ANGULAR.arcsec * factor, arcsec_per_pixel)


def solar_fov_pixels(arcsec_per_pixel: float, *, radius_factor: float) -> float:
    """Output field-of-view size in pixels, as a multiple of the reference solar radius."""
    return scaled_reference_radius_px(arcsec_per_pixel, factor=radius_factor)


def reference_solar_radius_px(arcsec_per_pixel: float) -> float:
    """One reference solar radius, in pixels."""
    return scaled_reference_radius_px(arcsec_per_pixel, factor=1.0)
