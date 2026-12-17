def arcsec_to_pixels(
    arcsec: float,
    arcsec_per_pixel: float,
) -> float:
    return arcsec / arcsec_per_pixel


def pixels_to_arcsec(
    pixels: float,
    arcsec_per_pixel: float,
) -> float:
    return pixels * arcsec_per_pixel
