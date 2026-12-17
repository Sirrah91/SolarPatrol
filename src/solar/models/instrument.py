from dataclasses import field
import astropy.units as u
from astropy.coordinates import SpectralCoord

from src.solar.models.wavelength import Wavelength
from src.clouds.models import CloudScoreThresholds
from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.core.logging import get_logger

logger = get_logger("solar.models.instrument")


@dataclass_model
class Instrument(Serializable):
    """
    Immutable description of an observing instrument_code.
    """

    # ------------------------------------------------------------------
    # Identification
    # ------------------------------------------------------------------

    name: str
    code: str = ""
    display_name: str = ""

    # ------------------------------------------------------------------
    # Hardware
    # ------------------------------------------------------------------

    telescope: str
    detector: str = ""
    filter: str = ""

    # ------------------------------------------------------------------
    # Spectral properties
    # ------------------------------------------------------------------

    wavelength: Wavelength
    bandpass: SpectralCoord | u.Quantity | None = None

    # ------------------------------------------------------------------
    # Calibration & Configuration
    # ------------------------------------------------------------------

    pixel_scale_arcsec: float
    cloud_thresholds_override: CloudScoreThresholds | None

    # ------------------------------------------------------------------
    # Derived (computed once in __post_init__, not re-evaluated per access)
    # ------------------------------------------------------------------

    cloud_thresholds: CloudScoreThresholds = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.code:
            object.__setattr__(self, "code", self.name)
        if not self.display_name:
            object.__setattr__(self, "display_name", self.name)

        if self.bandpass is not None and not isinstance(self.bandpass, SpectralCoord):
            object.__setattr__(self, "bandpass", SpectralCoord(self.bandpass))

        object.__setattr__(self, "cloud_thresholds", self._resolve_cloud_thresholds())

    def _resolve_cloud_thresholds(self) -> CloudScoreThresholds:
        """
        Determine the effective cloud thresholds once at construction time.

        Precedence: explicit per-instrument override > wavelength hardware
        default. Raises if neither is defined.
        """
        if self.cloud_thresholds_override is not None:
            logger.debug(
                f"Using custom cloud threshold override for instrument '{self.name}' "
                f"({self.wavelength.name}): {self.cloud_thresholds_override}"
            )
            return self.cloud_thresholds_override

        if self.wavelength.default_cloud_thresholds is not None:
            logger.info(
                f"Applying hardware default cloud thresholds for wavelength '{self.wavelength.name}' "
                f"on instrument '{self.name}'."
            )
            return self.wavelength.default_cloud_thresholds

        raise ValueError(
            f"No cloud thresholds defined for instrument '{self.name}' "
            f"or wavelength '{self.wavelength.name}'."
        )
