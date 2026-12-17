from astropy.io import fits

from typing import Generic
from src.core.types import AnyFitsDataArray
from src.core.models import Serializable
from src.core.decorators import dataclass_model


@dataclass_model
class FitsImage(Serializable, Generic[AnyFitsDataArray]):
    data: AnyFitsDataArray
    header: fits.Header
