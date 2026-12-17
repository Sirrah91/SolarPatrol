"""Non-physical inputs used while exporting one FITS image HDU."""
from pathlib import Path
from typing import Literal

from astropy.io import fits

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.paths.output import OutputFile


@dataclass_model
class FITSContext(Serializable):
    """FITS export and SOLARNET metadata settings.

    This context holds file/export choices and scalar metadata that cannot be
    inferred reliably. Physical observation quantities remain on SolarObservation.
    texposur_s and polcangl_deg are plain numbers in the units stated by their
    names; the builder converts them to Astropy quantities when passing them to
    the metadata model.

    solarnet_minimum is a warning threshold, not a cap on the computed SOLARNET
    level. The level is calculated from the keywords actually written.
    """

    output_file: OutputFile | None = None
    input_file: Path | str | None = None
    original_header: fits.Header | None = None
    derotated: bool = False

    extname_index: int | None = None

    observation_program: str = "Solar Patrol"
    object_name: str = "SUN"

    data_type: Literal["narrow_band", "white_light"] = "narrow_band"
    polarimetric: bool = False
    solarnet_minimum: float = 0.5

    # Optional descriptive metadata for the saved data array.
    btype: str = "Intensity"
    bunit: str | None = None
    waveref: Literal["air", "vacuum"] | None = None
    blank: int | None = None

    # Exposure-summing metadata. TEXPOSUR is in seconds.
    nsumexp: int | None = None
    texposur_s: float | None = None

    # Polarimetric metadata. POLCANGL is in degrees.
    polcconv: str | None = None
    polcangl_deg: float | None = None

    point_id: str | None = None
    pointing_sequence: str | None = None

    # Compatibility aliases can be disabled independently if a downstream
    # product requires a strictly canonical keyword set.
    hmi_compatibility: bool = True
    hinode_compatibility: bool = True
