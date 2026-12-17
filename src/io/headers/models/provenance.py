"""
Informative keywords that are neither WCS nor SOLARNET.

Same shape as SolarWCS / SolarNet: ``write_*`` builders and one ``apply``.

  OBJECT      observed object (FITS standard)
  ORIGFILE    raw input file name
  OBS_PROG    observation program
  CREATOR     software that captured the image (camera software)
  VERS_SW     version of that software
  PROC_SW     processing software = this pipeline (NAME)
  PROC_VER    its version (VERSION)

CREATOR / VERS_SW are copied from the original header (SWCREATE, or its own
CREATOR / VERS_SW). SOLARNET defines these two as the pipeline that produced
the file, so SolarNet lists them in SOLNETEX; the pipeline itself is PROC_SW /
PROC_VER. No defaults: if the original header does not say, nothing is written.
"""
from astropy.io import fits

from src.core.decorators import dataclass_model
from src.core.metadata import NAME, VERSION
from src.core.models import Serializable
from src.io.headers.context import FITSContext
from src.paths.parsing import parse_path

from src.io.headers.models.base import HeaderWriter


@dataclass_model
class Provenance(HeaderWriter, Serializable):
    context: FITSContext | None = None
    object_name: str = "SUN"
    overwrite: bool = False          # this instance's default for _put; a per-call overwrite= wins

    @property
    def _original(self) -> fits.Header | None:
        return self.context.original_header if self.context else None

    def write_observed_object(self, header: fits.Header) -> None:
        object_name = self.context.object_name if self.context is not None else self.object_name
        self._put(header, "OBJECT", object_name, "Observed object")

    def write_input_file(self, header: fits.Header) -> None:
        if self.context is not None and self.context.input_file is not None:
            self._put(header, "ORIGFILE", str(parse_path(self.context.input_file).name),
                      "Original raw filename")

    def write_program(self, header: fits.Header) -> None:
        if self.context is not None:
            self._put(header, "OBS_PROG", self.context.observation_program, "Observation program")

    def write_capture_software(self, header: fits.Header) -> None:
        """Copy capture software from ACQSOFT/ACQVER or parse legacy SWCREATE."""
        original = self._original
        if original is None:
            return

        acqsoft = self._first(original, "ACQSOFT")
        if acqsoft and str(acqsoft).strip():
            name = str(acqsoft).strip()
            version = self._first(original, "ACQVER")
        else:
            swcreate = self._first(original, "SWCREATE")
            if not swcreate:
                return

            raw = str(swcreate)
            name = raw[:8].strip()
            version = raw[9:].strip() or None

            if not name:
                return

        self._put(header, "ACQSOFT", name, "Capture software")
        if version is not None:
            self._put(header, "ACQVER", version, "Capture software version")

    def write_processing_software(self, header: fits.Header) -> None:
        self._put(header, "CREATOR", NAME, "Processing software", overwrite=True)
        self._put(header, "VERS_SW", VERSION, "Processing software version", overwrite=True)

    def apply(self, header: fits.Header) -> fits.Header:
        self.write_observed_object(header)
        self.write_input_file(header)
        self.write_program(header)
        self.write_capture_software(header)
        self.write_processing_software(header)
        return header
