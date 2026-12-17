import astropy.units as u
from astropy.coordinates import SpectralCoord

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.clouds.models import CloudScoreThresholds


@dataclass_model
class Wavelength(Serializable):
    """
    Immutable description of an observed spectral line or band.
    """

    name: str

    wavelength: SpectralCoord | u.Quantity

    limb_darkening_coefficients: tuple[float, ...]
    default_cloud_thresholds: CloudScoreThresholds | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.wavelength, SpectralCoord):
            object.__setattr__(self, "wavelength", SpectralCoord(self.wavelength))
