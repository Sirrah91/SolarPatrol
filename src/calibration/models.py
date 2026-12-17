"""Calibration Models."""
from typing import Self
import numpy as np

from src.core.constants import FP
from src.core.models import Serializable
from src.core.types import CalibrationArray
from src.config.calibration import CalibrationConfig
from src.core.decorators import dataclass_model


def limb_darkening_model(
        coefs: tuple[float, ...],
        mu: CalibrationArray
) -> CalibrationArray:
    """Evaluate the limb-darkening polynomial I(µ)/I(1) = Σ aₙ µⁿ."""
    # Evaluate polynomial and divide by the sum of coefficients
    model = np.polynomial.polynomial.polyval(mu, coefs).astype(FP, copy=False) / sum(coefs)

    # Set outside-disk region to unity (no modification)
    model[np.isnan(mu)] = 1.0
    return model


@dataclass_model
class CalibrationFrames(Serializable):
    """
    Loaded calibration frames, ready for sequential application.

    Both fields default to ``None``; an absent frame simply skips that
    correction step without requiring any extra boolean flag at the call site.
    """

    dark: CalibrationArray | None = None
    flat: CalibrationArray | None = None

    # ------------------------------------------------------------------
    # Convenience predicates
    # ------------------------------------------------------------------

    @property
    def has_dark(self) -> bool:
        """``True`` if a dark frame is available."""
        return self.dark is not None

    @property
    def has_flat(self) -> bool:
        """``True`` if a flat field is available."""
        return self.flat is not None

    @property
    def any_loaded(self) -> bool:
        """``True`` if at least one calibration frame is available."""
        return self.has_dark or self.has_flat


# ---------------------------------------------------------------------------
# Calibration  frames + correction settings (runtime combination)
# ---------------------------------------------------------------------------

@dataclass_model
class Calibration(Serializable):
    """Loaded calibration frames combined with correction settings."""
    frames: CalibrationFrames
    apply_derotation: bool
    apply_ld_correction: bool
    fill_value: float
    background_value: float | None

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def prepare(cls, config: CalibrationConfig) -> Self:
        """Load frames from disk and combine with config flags."""
        from src.calibration.sequence import load_calibration_frames
        return cls(
            frames=load_calibration_frames(
                dark_file=config.dark_frame_file,
                flat_file=config.flat_field_file,
            ),
            apply_derotation=config.apply_derotation,
            apply_ld_correction=config.apply_ld_correction,
            fill_value=config.fill_value,
            background_value=config.background_value,
        )

    # ------------------------------------------------------------------
    # Predicates
    # ------------------------------------------------------------------

    @property
    def apply_background_replacement(self) -> bool:
        """``True`` when off-disk pixels should be replaced."""
        return self.background_value is not None
