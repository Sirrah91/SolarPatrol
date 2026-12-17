from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.solar.models.instrument import Instrument
from src.solar.models.observatory import Observatory
from src.solar.models.wavelength import Wavelength


@dataclass_model
class ObservationSetup(Serializable):
    """
    Fixed observing setup.

    Describes the instrument_code and observing site used to acquire
    a collection of observations.
    """

    instrument: Instrument
    observatory: Observatory

    @property
    def wavelength(self) -> Wavelength:
        return self.instrument.wavelength
