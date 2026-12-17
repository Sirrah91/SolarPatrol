"""
SOLARNET metadata (spec v3.2.4) for ground-based, full-disc filter imagers.

Same shape as SolarWCS: a model holding the proposed information, small
``write_*`` builders, and one ``apply(header)``.

Inputs (all optional; whatever is missing is taken from the header):
  observation  SolarObservation -> instrument, obstime, exposure, observer
  context      FITSContext      -> output file name, original (raw) header
  header       the header being filled (existing keywords are used as sources)

Overlap: keywords other models also write are fine. SolarNet writes what it
needs to stand alone (the required WCS ones via SolarWCS itself, not a copy);
first writer wins, so combining models in any order stays consistent.

Ownership: this model writes the *descriptive* SOLARNET keywords. WCS keywords
(CTYPE/CUNIT/CRPIX/CRVAL/CDELT/CNAME, PC, ...) belong to SolarWCS; legacy
aliases (DATE-OBS, T_OBS, MJD-*, PROC_SW, ...) to the compatibility layer.
They are only *checked* here, when the compliance level is decided.

Best effort, no version gates
  Every ``write_*`` runs on every ``apply``; each writes whatever it can
  derive or find (explicit value > original header > existing header). Nothing
  is withheld because a lower level was requested, so asking for 0.5 can
  still produce 1.0, or something in between.

  Data-type dependence lives *inside* the builders (e.g. OBS_VR only for a
  narrow-band line imager), not in version branches.

Compliance
  ``SOLARNET`` is computed from what the header ends up containing: 1.0 if
  every keyword required for this data type is present, else 0.5 if the spec
  minimum holds, else it is not written. ``minimum`` only sets what is worth
  a warning: with ``minimum=FULL`` the missing keywords are logged whenever
  1.0 is not reached.

Data-type configuration
  data_type            "narrow_band" or "white_light"; narrow-band data gets
                       OBS_VR, SPECSYS, VELOSYS
  polarimetric         independent switch; writes POLCCONV/POLCANGL, so a
                       narrow-band observation may also be polarimetric

Missing pixels
  Always assumed present. Float HDUs (BITPIX < 0) mark them with NaN, which
  needs no keyword. Integer HDUs (BITPIX > 0) must declare the marker value in
  BLANK (an integer), so ``blank`` is required for them. Needs BITPIX in the
  header, i.e. a header attached to its data.

Needed from elsewhere
  * models/wcs.py (final SolarWCS): required WCS keywords incl. CNAME1/2; CROTA2
    and the PC matrix stay there
  * CHECKSUM/DATASUM come from hdu.add_checksum() at save time and are
    assumed present when the level is decided
"""
from enum import Enum
from typing import Any, Iterable, Literal

import astropy.units as u
from astropy.coordinates import Angle
from astropy.io import fits
from astropy.time import Time, TimeDelta

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.core.logging import get_logger
from src.time.parsing import parse_time_to_astropy
from src.io.headers.context import FITSContext
from src.io.headers.readers import get_exposure
from src.io.headers.utils import safe_round
from src.solar.models.observation import SolarObservation
from src.solar.models.observer import SolarObserverGeometry

from src.io.headers.models.base import HeaderWriter
from src.io.headers.models.wcs import SolarWCS

log = get_logger("io.headers.models.solarnet")

DataType = Literal["narrow_band", "white_light"]


class Compliance(float, Enum):
    PARTIAL = 0.5
    FULL = 1.0


# Requirement sets -----------------------------------------------------------
# Sources: prose spec Part B sec. 13-15; CNAME1/2 and TIMESYS because the
# official package requires them for obs HDUs. The official validator does not
# check POINT_ID/XPOSURE/WAVE*, so passing it is necessary, not sufficient.

_PARTIAL_REQUIRED = frozenset({"EXTNAME", "OBS_HDU", "DATE-BEG", "DATEREF"})

_FULL_REQUIRED = _PARTIAL_REQUIRED | frozenset({
    "FILENAME", "DATE", "ORIGIN", "DATASUM", "CHECKSUM", "TIMESYS",
    "CTYPE1", "CTYPE2", "CUNIT1", "CUNIT2",
    "CRPIX1", "CRPIX2", "CRVAL1", "CRVAL2", "CDELT1", "CDELT2",
    "CNAME1", "CNAME2",
    "OBSGEO-X", "OBSGEO-Y", "OBSGEO-Z",
    "BTYPE", "BUNIT", "XPOSURE",
    "TELESCOP", "INSTRUME",
    "WAVEUNIT", "WAVEREF", "WAVEMIN", "WAVEMAX",
    "POINT_ID",
})


_ADDED_ON_SAVE = frozenset({"CHECKSUM", "DATASUM"})   # hdu.add_checksum() while saving


def validate_unique_extnames(headers: Iterable[fits.Header]) -> None:
    """Raise ValueError if a FITS file's headers lack unique EXTNAMEs.

    Call this from the file-assembly layer after all HDUs have been prepared.
    A single SolarNet.apply(header) call cannot check uniqueness across a file
    because it sees only one header.
    """
    seen: dict[str, int] = {}
    for hdu_index, header in enumerate(headers):
        name = header.get("EXTNAME")
        if not isinstance(name, str) or not name:
            raise ValueError(f"HDU {hdu_index} has no string EXTNAME")
        if name.startswith(" ") or "," in name or ";" in name:
            raise ValueError(f"HDU {hdu_index} has an invalid EXTNAME {name!r}")
        comparable_name = name.rstrip()
        if comparable_name in seen:
            raise ValueError(
                f"EXTNAME {name!r} is repeated in HDUs {seen[comparable_name]} and {hdu_index}"
            )
        seen[comparable_name] = hdu_index


@dataclass_model
class SolarNet(HeaderWriter, Serializable):
    observation: SolarObservation | None = None
    context: FITSContext | None = None

    # Explicit values override FITSContext settings; None means read context.
    minimum: Compliance | None = None
    overwrite: bool = False

    data_type: DataType | None = None
    polarimetric: bool | None = None
    extname_index: int | None = None

    btype: str | None = None
    bunit: str | None = None
    waveref: Literal["air", "vacuum"] | None = None
    point_id: str | None = None
    pointing_sequence: str | None = None
    blank: int | None = None
    nsumexp: int | None = None
    texposur: u.Quantity | None = None
    polcconv: str | None = None
    polcangl: float | Angle | u.Quantity | None = None
    solnetex: tuple[str, ...] = ()

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------

    @property
    def _original(self) -> fits.Header | None:
        return self.context.original_header if self.context else None

    def _instrument(self):
        return self.observation.instrument if self.observation else None

    def _obstime(self, header: fits.Header) -> Time | None:
        if self.observation is not None:
            return self.observation.obstime
        raw = self._first(header, "DATE-BEG", "DATE-OBS", "TSTART")
        if raw is None:
            raw = self._first(self._original, "DATE-BEG", "DATE-OBS", "TSTART")
        return parse_time_to_astropy(raw, default_scale="utc") if raw else None

    def _setting(self, name: str, default: Any = None) -> Any:
        """Resolve an explicit model override, then its FITSContext setting."""
        explicit_value = getattr(self, name, None)
        if explicit_value is not None:
            return explicit_value

        context_name = {
            "minimum": "solarnet_minimum",
            "texposur": "texposur_s",
            "polcangl": "polcangl_deg",
        }.get(name, name)
        value = getattr(self.context, context_name, None) if self.context else None
        if value is None:
            return default
        if name == "minimum":
            return Compliance(value)
        if name == "texposur" and not isinstance(value, u.Quantity):
            return float(value) * u.s
        return value

    def _value_from_sources(
        self,
        header: fits.Header,
        explicit_value: Any,
        observation_attribute: str,
        keyword: str,
    ) -> Any:
        """Return explicit > observation > original header > current header."""
        if explicit_value is not None:
            return explicit_value
        if self.observation is not None:
            value = getattr(self.observation, observation_attribute, None)
            if value is not None:
                return value
        value = self._first(self._original, keyword)
        if value is not None:
            return value
        return self._first(header, keyword)

    def _sum_count(self, header: fits.Header) -> int | None:
        value = self._value_from_sources(
            header, self._setting("nsumexp"), "nsumexp", "NSUMEXP"
        )
        if value is None:
            return None
        count = int(value)
        if count < 1 or float(value) != count:
            raise ValueError(f"NSUMEXP must be a positive integer, got {value!r}")
        return count

    def _single_exposure(self, header: fits.Header) -> u.Quantity | None:
        value = self._value_from_sources(
            header, self._setting("texposur"), "texposur", "TEXPOSUR"
        )
        if value is None:
            return None
        if isinstance(value, u.Quantity):
            return value.to(u.s)
        # FITS TEXPOSUR is expressed in seconds.
        return float(value) * u.s

    def _exposure(self, header: fits.Header) -> u.Quantity | None:
        """Return the resolved exposure, falling back to the shared header resolver."""
        if self.observation is not None and self.observation.exposure is not None:
            return self.observation.exposure

        return get_exposure(header)

    def _observer(self, header: fits.Header) -> SolarObserverGeometry | None:
        if self.observation is not None:
            return self.observation.observer
        try:
            return SolarObserverGeometry.from_header(header)
        except KeyError:
            return None

    # ------------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------------

    def write_identity(self, header: fits.Header) -> None:
        instrument = self._instrument()
        base_name = (instrument.display_name or instrument.name) if instrument else None
        extname_index = self._setting("extname_index")
        if extname_index is not None and extname_index < 1:
            raise ValueError("extname_index must be a positive, 1-based index")
        extname = base_name
        if extname is not None and extname_index is not None:
            extname = f"{extname} {extname_index:02d}"
        if extname is not None and (
            extname.startswith(" ") or "," in extname or ";" in extname
        ):
            raise ValueError(f"Invalid SOLARNET EXTNAME: {extname!r}")

        self._put(header, "EXTNAME", extname, "Name of HDU", overwrite=True)
        self._put(header, "OBS_HDU", 1, "This HDU contains observational data", overwrite=True)
        if self.context is not None and self.context.output_file is not None:
            self._put(header, "FILENAME", self.context.output_file.basename, "FITS file name",
                      overwrite=True)
        self._put(header, "DATE", Time.now().isot, "[UTC] FITS header creation time",
                  overwrite=True)

    def write_origin(self, header: fits.Header) -> None:
        if self.observation is None:
            return
        observatory = self.observation.observer.observatory
        instrument = self._instrument()
        if observatory.institution:
            self._put(header, "ORIGIN", observatory.institution, "Institution that created the file")
        if observatory.department:
            self._put(header, "OBSRVTRY", observatory.department, "Observatory")
        if observatory.info_url:
            self._put(header, "INFO_URL", observatory.info_url, "Data set resource web page")
        self._put(header, "TELESCOP", instrument.telescope, "Telescope")
        self._put(header, "INSTRUME", instrument.name, "Instrument")
        if instrument.detector:
            self._put(header, "DETECTOR", instrument.detector, "Detector")
        if instrument.filter:
            self._put(header, "FILTER", instrument.filter, "Filter")

    def write_time(self, header: fits.Header) -> None:
        obstime = self._obstime(header)
        if obstime is None:
            return
        t0 = obstime.utc
        exposure = self._exposure(header)
        self._put(header, "DATE-BEG", t0.isot, "[UTC] Start of observation")
        self._put(header, "DATEREF", t0.isot, "[UTC] Time coordinate zero point")
        self._put(header, "TIMESYS", "UTC", "Time scale of DATE-* keywords")
        if exposure is not None:
            dt = TimeDelta(exposure)
            self._put(header, "DATE-AVG", (t0 + dt / 2).isot, "[UTC] Mid-point of observation")
            self._put(header, "DATE-END", (t0 + dt).isot, "[UTC] End of observation")
            self._put(header, "XPOSURE", safe_round(exposure.to_value(u.s)), "[s] Total effective exposure time")
            self._put(header, "TIMEUNIT", "s", "Unit of time-related values (XPOSURE)")

    def write_summed_exposure(self, header: fits.Header) -> None:
        """Write the count and single-frame exposure for summed data."""
        nsumexp = self._sum_count(header)
        texposur = self._single_exposure(header)
        if nsumexp is not None:
            self._put(header, "NSUMEXP", nsumexp, "Number of summed exposures")
        if texposur is not None:
            self._put(header, "TEXPOSUR", safe_round(texposur.to_value(u.s)),
                      "[s] Single-exposure time")

    def write_required_wcs(self, header: fits.Header) -> None:
        """
        WCS keywords SOLARNET requires (CTYPE, CUNIT, CNAME, CRPIX, CRVAL, CDELT),
        so SolarNet alone can reach 1.0. Delegated to SolarWCS: one implementation,
        and with first-writer-wins an earlier/later SolarWCS.apply changes nothing.
        """
        if self.observation is None:
            return
        obs = self.observation
        wcs = SolarWCS(geometry=obs.geometry, ephemeris=obs.ephemeris,
                       observer=obs.observer, overwrite=self.overwrite)
        wcs.write_coordinate_system(header)
        wcs.write_geometry(header)

    def write_observer_location(self, header: fits.Header) -> None:
        if self.observation is None:
            return
        obs = self.observation.observer.observatory
        for axis, q in zip("XYZ", (obs.x, obs.y, obs.z)):
            self._put(header, f"OBSGEO-{axis}", safe_round(q.m), "[m] Observer ITRS coordinate")
        # Same site as geodetic coordinates (FITS WCS Paper VII); X/Y/Z win if they ever disagree.
        self._put(header, "OBSGEO-L", safe_round(obs.lon.deg), "[deg] Observer geodetic longitude")
        self._put(header, "OBSGEO-B", safe_round(obs.lat.deg), "[deg] Observer geodetic latitude")
        self._put(header, "OBSGEO-H", safe_round(obs.height.m), "[m] Observer height above ellipsoid")

    def write_wavelength(self, header: fits.Header) -> None:
        waveref = self._setting("waveref") or self._first(self._original, "WAVEREF")
        self._put(header, "WAVEREF", waveref, "Wavelengths in air or vacuum")
        instrument = self._instrument()
        if instrument is None:
            return
        wl = instrument.wavelength.wavelength.AA
        self._put(header, "WAVEUNIT", -10, "Wavelength unit: 10^(WAVEUNIT) m = Angstrom")
        self._put(header, "WAVELNTH", safe_round(wl), "[Angstrom] Characteristic wavelength")
        if instrument.bandpass is not None:
            bp = instrument.bandpass.AA
            self._put(header, "WAVEMIN", safe_round(wl - bp / 2), "[Angstrom] Min wavelength (WAVELNTH-bandpass/2)")
            self._put(header, "WAVEMAX", safe_round(wl + bp / 2), "[Angstrom] Max wavelength (WAVELNTH+bandpass/2)")

    def write_data_description(self, header: fits.Header) -> None:
        """
        BUNIT describes the data array *as saved*, so it must come from the step
        that last changed the scale (``bunit``) or from the header being filled.
        It is deliberately NOT inherited from the original/raw header: raw 'DN'
        would silently survive a normalisation.
        """
        self._put(header, "BTYPE", self._setting("btype", "Intensity"), "Type of data")
        self._put(header, "BUNIT", self._setting("bunit"), "Physical units of data")
        if header.get("BITPIX", 0) > 0:           # float HDUs: NaN is the marker, no keyword
            self._put(header, "BLANK", self._setting("blank"), "Value of missing pixels")

    def write_radial_velocity(self, header: fits.Header) -> None:
        """Describe observer velocity for narrow-band data without correction.

        This pipeline leaves wavelength coordinates uncorrected. OBS_VR is
        stored in m/s; SPECSYS/VELOSYS state that the wavelength correction was
        not applied. If a future pipeline applies a correction, these values
        must be updated to describe that corrected coordinate system.
        """
        observer = self._observer(header)
        if observer is None:
            return
        self._put(header, "OBS_VR", safe_round(observer.radial_velocity.to_value(u.m / u.s)),
                  "[m/s] Observer outward velocity w.r.t. Sun")
        self._put(header, "SPECSYS", "TOPOCENT",
                  "Spectral reference frame = observer")
        self._put(header, "VELOSYS", 0.0,
                  "[m/s] No velocity correction applied")

    def write_polarimetry(self, header: fits.Header) -> None:
        """Write Part B's mandatory Stokes reference metadata when applicable."""
        if not self._setting("polarimetric", False):
            return
        polcconv = self._value_from_sources(
            header, self._setting("polcconv"), "polcconv", "POLCCONV"
        )
        polcangl = self._value_from_sources(
            header, self._setting("polcangl"), "polcangl", "POLCANGL"
        )
        if isinstance(polcangl, u.Quantity | Angle):
            polcangl = polcangl.to_value(u.deg)
        self._put(header, "POLCCONV", polcconv,
                  "Reference system for Stokes vectors")
        self._put(header, "POLCANGL", polcangl,
                  "[deg] Counter-clockwise rotation around +HPRZ")

    def write_grouping(self, header: fits.Header) -> None:
        """Use a logged sequence ID when available; otherwise group by UTC day."""
        point_id = self._setting("point_id")
        if point_id is None:
            point_id = self._first(self._original, "POINT_ID")
        if point_id is None:
            obstime = self._obstime(header)
            if obstime is not None:
                date_id = obstime.utc.strftime("%Y%m%d")
                point_id = (
                    f"{date_id}_{self._setting('pointing_sequence')}"
                    if self._setting("pointing_sequence")
                    else date_id
                )
        self._put(header, "POINT_ID", point_id,
                  "Pointing or observing-sequence ID")

    def write_exceptions(self, header: fits.Header) -> None:
        """
        SOLNETEX: keywords this pipeline uses with a non-SOLARNET meaning, kept
        for existing utilities.
        """
        present = [k for k in self.solnetex if k in header]
        if present:
            self._put(header, "SOLNETEX", ",".join(present), "Keywords used in non-SOLARNET sense",
                      overwrite=True)

    # ------------------------------------------------------------------
    # Compliance
    # ------------------------------------------------------------------

    def required_keywords(self, level: Compliance, header: fits.Header) -> frozenset[str]:
        if level is Compliance.PARTIAL:
            return _PARTIAL_REQUIRED

        required = set(_FULL_REQUIRED)
        if self._setting("data_type", "narrow_band") == "narrow_band":
            required |= {"OBS_VR", "SPECSYS", "VELOSYS"}
        if self._setting("polarimetric", False):
            required |= {"POLCCONV", "POLCANGL"}
        if header.get("BITPIX", 0) > 0:
            required.add("BLANK")

        # This model supports the Part B fixed-single-exposure-time sum case.
        nsumexp = self._sum_count(header)
        if nsumexp is not None and nsumexp > 1:
            required |= {"NSUMEXP", "TEXPOSUR"}
        return frozenset(required)

    def missing(self, level: Compliance, header: fits.Header) -> list[str]:
        present = set(header.keys()) | _ADDED_ON_SAVE
        return sorted(self.required_keywords(level, header) - present)

    def write_compliance(self, header: fits.Header) -> None:
        """SOLARNET = highest level the header supports (never capped)."""
        partial_gaps = self.missing(Compliance.PARTIAL, header)
        if partial_gaps:
            log.warning("SOLARNET not stamped, partial minimum missing: %s", partial_gaps)
            header.pop("SOLARNET", None)
            return
        full_gaps = self.missing(Compliance.FULL, header)
        if full_gaps and self._setting("minimum", Compliance.PARTIAL) is Compliance.FULL:
            log.warning("SOLARNET=1.0 wanted but only 0.5 supported; missing: %s", full_gaps)
        level = Compliance.PARTIAL if full_gaps else Compliance.FULL
        header.set("SOLARNET", float(level), "Fully SOLARNET-compliant=1.0, partially=0.5")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def apply(self, header: fits.Header) -> fits.Header:
        self.write_identity(header)
        self.write_origin(header)
        self.write_time(header)
        self.write_summed_exposure(header)
        self.write_required_wcs(header)
        self.write_observer_location(header)
        self.write_data_description(header)
        self.write_wavelength(header)
        self.write_radial_velocity(header)
        self.write_polarimetry(header)
        self.write_grouping(header)
        self.write_exceptions(header)
        self.write_compliance(header)
        return header
