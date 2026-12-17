"""Create SPASE 2.7.2 XML metadata for Solar Patrol FITS products.

One stable Collection is maintained per product family. Each pipeline run adds
one NumericalData resource; each FITS output from that run is a Granule.
Unknown operating dates and archive details remain visible TODO comments.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from typing import Any, Literal, Mapping
from urllib.parse import quote
from uuid import uuid4
import xml.etree.ElementTree as ET

import astropy.units as u
from astropy.io import fits
from astropy.time import Time

from src.paths.output import OutputFile
from src.core.logging import get_logger
from src.calibration.models import Calibration
from src.solar.models.descriptor import ObservationSetup
from src.solar.models.instrument import Instrument
from src.solar.models.observatory import Observatory
from src.pipeline.models import ProcessGroupResult
from src.pipeline.models import PipelineRunResult

logger = get_logger("connectors.spase")

SPASE_VERSION = "2.7.2"
SPASE_NAMESPACE = "http://www.spase-group.org/data/schema"
SPASE_SCHEMA_URL = "https://spase-group.org/data/schema/spase-latest.xsd"
ET.register_namespace("", SPASE_NAMESPACE)
ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")

DataType = Literal["narrow_band", "white_light", "polarimetric"]


@dataclass(frozen=True)
class SpaseProductSettings:
    """Stable identity and controlled-vocabulary choices for one product family.

    The default naming-authority token is provisional. Register it with SPASE
    before publishing descriptors. ObservationSetup and the prepared Calibration model are
    passed separately to write_spase_run.
    """

    data_type: DataType = "narrow_band"
    naming_authority: str = "SPS-ASU-CAS"
    naming_authority_registered: bool = False
    collection_key: str | None = None
    collection_name: str | None = None
    product_name: str = "Solar Patrol solar image data"
    description: str = (
        "Ground-based, full-disc solar observations acquired by the Solar Patrol "
        "filter imager and processed by the Solar Patrol pipeline."
    )
    observation_program: str = "Solar Patrol"
    instrument_name: str | None = None
    instrument_id: str | None = None
    observatory_id: str | None = None
    repository_id: str | None = None
    access_base_url: str | None = None
    file_format: str = "FITS"
    spectral_range: str | None = None
    measurement_types: tuple[str, ...] = ("ImageIntensity",)
    observed_region: str | None = None
    processing_level: str | None = None
    instrument_type: str = "Imager"
    parameter_name: str = "Solar image signal"
    parameter_key: str | None = None
    parameter_description: str | None = None
    wave_quantity: str | None = None
    parameter_units: str | None = None
    contact_organization: str = (
        "Solar Patrol Service, Astronomical Institute of the Czech Academy of Sciences"
    )
    contact_name: str | None = None
    contact_email: str | None = None
    metadata_directory: Path | str | None = None
    observatory_operating_span: tuple[str, str | None] | None = None
    instrument_operating_span: tuple[str, str | None] | None = None

    def __post_init__(self) -> None:
        authority = self.naming_authority.strip()
        if not authority or not re.fullmatch(r"[A-Za-z0-9._-]+", authority):
            raise ValueError("naming_authority must be one SPASE authority token.")
        object.__setattr__(self, "naming_authority", authority)
        if self.collection_key is None:
            object.__setattr__(self, "collection_key", self.data_type)
        if self.spectral_range is None:
            if self.data_type == "white_light":
                object.__setattr__(self, "spectral_range", "WhiteLight")
            elif self.data_type == "narrow_band":
                object.__setattr__(self, "spectral_range", "Halpha")
        if self.observed_region is None:
            region = {
                "white_light": "Sun.Photosphere",
                "narrow_band": "Sun.Chromosphere",
                "polarimetric": "Sun",
            }[self.data_type]
            object.__setattr__(self, "observed_region", region)
        if self.wave_quantity is None:
            quantity = "StokesParameters" if self.data_type == "polarimetric" else "Intensity"
            object.__setattr__(self, "wave_quantity", quantity)
        if not self.measurement_types:
            raise ValueError("At least one SPASE MeasurementType is required.")
        if self.contact_email is not None and "@" not in self.contact_email:
            raise ValueError("contact_email must be an email address or None.")

    @property
    def collection_id(self) -> str:
        key = _resource_component(self.collection_key or self.data_type)
        return f"spase://{self.naming_authority}/Collection/SolarPatrol/{key}"

    @property
    def repository_resource_id(self) -> str:
        return self.repository_id or (
            f"spase://{self.naming_authority}/Repository/SolarPatrolLocal"
        )


@dataclass(frozen=True)
class SpaseWriteResult:
    """Files and SPASE resource identifiers written for one pipeline run."""

    collection_file: OutputFile
    run_file: OutputFile
    collection_id: str
    numerical_data_id: str
    granule_ids: tuple[str, ...]


@dataclass(frozen=True)
class _GranuleInfo:
    record: ProcessGroupResult
    start: datetime
    stop: datetime
    exposure_seconds: float | None
    header: fits.Header


def write_spase_run(
        *,
        result: PipelineRunResult,
        settings: SpaseProductSettings,
        observation: ObservationSetup,
        calibration: Calibration | None = None,
        run_settings: object | None = None,
        generated_at: datetime | None = None,
) -> SpaseWriteResult:
    """Write one run descriptor and upsert the product family's Collection.

    Pass config.observation and a prepared Calibration instance. The optional
    run_settings may capture other run choices, but calibration metadata is
    summarized from the prepared model without serializing its frame arrays.
    FITS headers provide observation times, exposure, BUNIT, and fill value;
    ProcessGroupResult timestamps are used as temporal fallbacks. Repeating the
    same call is idempotent. Serialize concurrent updates to the same Collection.
    """
    logger.info(f"Updating SPASE XML collector for {settings.data_type} and creating NumericalData record")

    records = list(result.records)
    if not records:
        raise ValueError("Cannot describe a run with no successful FITS records.")

    granules: list[_GranuleInfo] = []
    for record in records:
        path = Path(record.fits_file.path)
        if not path.is_file():
            raise FileNotFoundError(f"FITS granule does not exist: {path}")
        if record.obs_time is None:
            raise ValueError(f"Missing observation time for {path.name}")
        granules.append(_granule_info(record))
    granules.sort(key=lambda item: (item.start, item.record.fits_file.path.name))

    starts = [item.start for item in granules]
    stops = [item.stop for item in granules]
    instrument = observation.instrument
    observatory = observation.observatory
    instrument_id = settings.instrument_id or _instrument_resource_id(settings, instrument)
    observatory_id = settings.observatory_id or _observatory_resource_id(settings, observatory)
    contact_id = _contact_resource_id(settings)
    repository_id = settings.repository_resource_id

    identity_payload = {
        "settings": _jsonable(settings),
        "observation": _jsonable(observation),
        "calibration": _calibration_identity(calibration),
        "run_settings": _jsonable(run_settings),
        "granules": [
            {
                "path": str(Path(item.record.fits_file.path).resolve()),
                "start": _format_datetime(item.start),
                "stop": _format_datetime(item.stop),
            }
            for item in granules
        ],
    }
    digest = sha256(
        json.dumps(identity_payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:12]
    run_id = (
        f"{starts[0].strftime('%Y%m%dT%H%M%S')}-"
        f"{stops[-1].strftime('%Y%m%dT%H%M%S')}-{digest}"
    )
    numerical_data_id = (
        f"spase://{settings.naming_authority}/NumericalData/SolarPatrol/"
        f"{_resource_component(settings.instrument_name or instrument.code or instrument.name or 'Imager')}/"
        f"{_resource_component(settings.collection_key or settings.data_type)}/{run_id}"
    )
    granule_ids = tuple(
        f"{numerical_data_id}/Granule/{_granule_component(item.record.fits_file.path)}"
        for item in granules
    )

    first_output = granules[0].record.fits_file
    if settings.metadata_directory is None:
        metadata_dir = (
                Path(first_output.path).parent
                / "spase"
                / _resource_component(settings.collection_key or settings.data_type)
        )
    else:
        metadata_dir = Path(settings.metadata_directory)
    metadata_dir.mkdir(parents=True, exist_ok=True)

    collection_file = OutputFile(
        path=metadata_dir / "collection.xml",
        group=first_output.group,
        file_mode=first_output.file_mode,
    )
    run_file = OutputFile(
        path=metadata_dir / f"dataset_{run_id}.xml",
        group=first_output.group,
        file_mode=first_output.file_mode,
    )
    stamp = _as_utc(generated_at or datetime.now(timezone.utc))

    run_root = _build_run_document(
        granules=granules,
        granule_ids=granule_ids,
        numerical_data_id=numerical_data_id,
        settings=settings,
        observation=observation,
        calibration=calibration,
        contact_id=contact_id,
        repository_id=repository_id,
        instrument_id=instrument_id,
        generated_at=stamp,
        dataset_start=min(starts),
        dataset_stop=max(stops),
    )
    _write_xml(run_root, run_file)

    collection_root = _load_or_create_collection(
        path=collection_file.path,
        settings=settings,
        observation=observation,
        instrument_id=instrument_id,
        observatory_id=observatory_id,
        contact_id=contact_id,
        repository_id=repository_id,
        access_url=_directory_access_url(granules[0].record.fits_file.path, settings),
        generated_at=stamp,
    )
    _upsert_collection_member(
        collection_root=collection_root,
        numerical_data_id=numerical_data_id,
        resource_name=_dataset_resource_name(settings, min(starts), max(stops)),
    )
    _write_xml(collection_root, collection_file)

    return SpaseWriteResult(
        collection_file=collection_file,
        run_file=run_file,
        collection_id=settings.collection_id,
        numerical_data_id=numerical_data_id,
        granule_ids=granule_ids,
    )


def _build_run_document(
        *,
        granules: list[_GranuleInfo],
        granule_ids: tuple[str, ...],
        numerical_data_id: str,
        settings: SpaseProductSettings,
        observation: ObservationSetup,
        calibration: Calibration | None,
        contact_id: str,
        repository_id: str,
        instrument_id: str,
        generated_at: datetime,
        dataset_start: datetime,
        dataset_stop: datetime,
) -> ET.Element:
    root = _new_spase_root()
    _append_publication_todos(root, settings)

    numerical = ET.SubElement(root, _tag("NumericalData"))
    _add_identity(numerical, numerical_data_id, settings.naming_authority, "NumericalData")
    _resource_header(
        numerical,
        name=_dataset_resource_name(settings, dataset_start, dataset_stop),
        release_date=generated_at,
        description=_dataset_description(settings, observation, calibration),
        contact_id=contact_id,
    )

    access = ET.SubElement(numerical, _tag("AccessInformation"))
    ET.SubElement(access, _tag("RepositoryID")).text = repository_id
    _append_access_url(
        access,
        name="Solar Patrol FITS data",
        url=_directory_access_url(granules[0].record.fits_file.path, settings),
        style="Listing",
        description="Directory or archive location containing this run's FITS granules.",
    )
    ET.SubElement(access, _tag("Format")).text = settings.file_format

    if settings.processing_level:
        ET.SubElement(numerical, _tag("ProcessingLevel")).text = settings.processing_level
    ET.SubElement(numerical, _tag("InstrumentID")).text = instrument_id
    for measurement_type in settings.measurement_types:
        ET.SubElement(numerical, _tag("MeasurementType")).text = measurement_type

    _append_temporal_description(numerical, granules)
    if settings.spectral_range:
        ET.SubElement(numerical, _tag("SpectralRange")).text = settings.spectral_range
    if settings.observed_region:
        ET.SubElement(numerical, _tag("ObservedRegion")).text = settings.observed_region
    _append_parameter(numerical, settings, observation, granules[0].header)

    for item, granule_id in zip(granules, granule_ids, strict=True):
        granule = ET.SubElement(root, _tag("Granule"))
        _add_identity(granule, granule_id, settings.naming_authority, "Granule")
        ET.SubElement(granule, _tag("ReleaseDate")).text = _format_datetime(generated_at)
        ET.SubElement(granule, _tag("ParentID")).text = numerical_data_id
        ET.SubElement(granule, _tag("StartDate")).text = _format_datetime(item.start)
        ET.SubElement(granule, _tag("StopDate")).text = _format_datetime(item.stop)
        source = ET.SubElement(granule, _tag("Source"))
        ET.SubElement(source, _tag("SourceType")).text = "Data"
        ET.SubElement(source, _tag("URL")).text = _granule_url(
            item.record.fits_file.path, settings
        )
    return root


def _load_or_create_collection(
        *,
        path: Path,
        settings: SpaseProductSettings,
        observation: ObservationSetup,
        instrument_id: str,
        observatory_id: str,
        contact_id: str,
        repository_id: str,
        access_url: str,
        generated_at: datetime,
) -> ET.Element:
    if path.exists():
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as exc:
            raise ValueError(f"Existing SPASE collection XML is invalid: {path}") from exc
        collection = root.find(_tag("Collection"))
        if collection is None:
            raise ValueError(f"Existing SPASE XML has no Collection resource: {path}")
        existing_id = collection.findtext(_tag("ResourceID"))
        if existing_id != settings.collection_id:
            raise ValueError(
                f"Collection file {path} has ID {existing_id!r}; expected "
                f"{settings.collection_id!r}. Choose another metadata directory."
            )
        for child in list(root):
            if not isinstance(child.tag, str):
                comment = child.text or ""
                if "naming-authority token is provisional" in comment or "configure the public repository URL" in comment:
                    root.remove(child)
        _append_publication_todos(root, settings)
    else:
        root = _new_spase_root()
        _append_publication_todos(root, settings)
        collection = ET.SubElement(root, _tag("Collection"))
        _add_identity(collection, settings.collection_id, settings.naming_authority, "Collection")
        _resource_header(
            collection,
            name=settings.collection_name or _collection_name(settings),
            release_date=generated_at,
            description=_collection_description(settings),
            contact_id=contact_id,
        )
        access = ET.SubElement(collection, _tag("AccessInformation"))
        ET.SubElement(access, _tag("RepositoryID")).text = repository_id
        _append_access_url(
            access,
            name="Solar Patrol collection and FITS data",
            url=access_url,
            style="Listing",
            description="Local output location until a public archive is configured.",
        )
        ET.SubElement(access, _tag("Format")).text = settings.file_format

    _upsert_resource(root, _build_person_resource(settings, contact_id, generated_at))
    _upsert_resource(
        root,
        _build_observatory_resource(
            settings, observation, observatory_id, contact_id, generated_at
        ),
    )
    _upsert_resource(
        root,
        _build_instrument_resource(
            settings, observation, instrument_id, observatory_id, contact_id, generated_at
        ),
    )
    if settings.repository_id is None:
        _upsert_resource(
            root,
            _build_local_repository_resource(
                settings, repository_id, contact_id, access_url, generated_at
            ),
        )
    return root


def _build_person_resource(
        settings: SpaseProductSettings, resource_id: str, generated_at: datetime
) -> ET.Element:
    person = ET.Element(_tag("Person"))
    _add_identity(person, resource_id, settings.naming_authority, "Person")
    ET.SubElement(person, _tag("ReleaseDate")).text = _format_datetime(generated_at)
    if settings.contact_name:
        ET.SubElement(person, _tag("PersonName")).text = settings.contact_name
    ET.SubElement(person, _tag("OrganizationName")).text = settings.contact_organization
    if settings.contact_email:
        ET.SubElement(person, _tag("Email")).text = settings.contact_email
    if not settings.contact_name:
        ET.SubElement(person, _tag("Note")).text = (
            "Organization-level metadata contact; add an individual contact when designated."
        )
    return person


def _build_observatory_resource(
        settings: SpaseProductSettings,
        observation: ObservationSetup,
        resource_id: str,
        contact_id: str,
        generated_at: datetime,
) -> ET.Element:
    observatory = observation.observatory
    name = _text(observatory.display_name or observatory.name)
    if not name:
        name = "Solar Patrol ground observatory (site details TODO)"
    resource = ET.Element(_tag("Observatory"))
    _add_identity(resource, resource_id, settings.naming_authority, "Observatory")
    _resource_header(
        resource,
        name=name,
        release_date=generated_at,
        description=_observatory_description(observatory),
        contact_id=contact_id,
        information_url=observatory.info_url,
    )
    location = ET.SubElement(resource, _tag("Location"))
    ET.SubElement(location, _tag("ObservatoryRegion")).text = "Earth"
    lat = _angle_degrees(observatory.lat)
    lon = _angle_degrees(observatory.lon)
    height_m = _length_meters(observatory.height)
    if lat is not None and lon is not None:
        ET.SubElement(location, _tag("CoordinateSystemName")).text = "WGS84"
        ET.SubElement(location, _tag("Latitude")).text = _number(lat)
        ET.SubElement(location, _tag("Longitude")).text = _number(lon)
    if height_m is not None:
        ET.SubElement(location, _tag("Elevation")).text = _number(height_m)
    if settings.observatory_operating_span:
        _append_operating_span(resource, settings.observatory_operating_span)
    else:
        resource.append(ET.Comment(
            " TODO: fill Observatory OperatingSpan with its known start date and optional stop date. "
        ))
    return resource


def _build_instrument_resource(
        settings: SpaseProductSettings,
        observation: ObservationSetup,
        resource_id: str,
        observatory_id: str,
        contact_id: str,
        generated_at: datetime,
) -> ET.Element:
    instrument = observation.instrument
    name = (
            _text(instrument.display_name)
            or _text(instrument.name)
            or _text(settings.instrument_name)
            or settings.product_name
    )
    resource = ET.Element(_tag("Instrument"))
    _add_identity(resource, resource_id, settings.naming_authority, "Instrument")
    _resource_header(
        resource,
        name=name,
        release_date=generated_at,
        description=_instrument_description(instrument, settings),
        contact_id=contact_id,
    )
    ET.SubElement(resource, _tag("InstrumentType")).text = settings.instrument_type
    ET.SubElement(resource, _tag("InvestigationName")).text = settings.observation_program
    if settings.instrument_operating_span:
        _append_operating_span(resource, settings.instrument_operating_span)
    ET.SubElement(resource, _tag("ObservatoryID")).text = observatory_id
    if settings.observed_region:
        ET.SubElement(resource, _tag("ObservedRegion")).text = settings.observed_region
    for measurement_type in settings.measurement_types:
        ET.SubElement(resource, _tag("MeasurementType")).text = measurement_type
    for keyword in _instrument_keywords(instrument):
        ET.SubElement(resource, _tag("Keyword")).text = keyword
    if not settings.instrument_operating_span:
        resource.append(ET.Comment(
            " TODO: fill Instrument OperatingSpan when its operating dates are known. "
        ))
    return resource


def _build_local_repository_resource(
        settings: SpaseProductSettings,
        resource_id: str,
        contact_id: str,
        access_url: str,
        generated_at: datetime,
) -> ET.Element:
    resource = ET.Element(_tag("Repository"))
    _add_identity(resource, resource_id, settings.naming_authority, "Repository")
    _resource_header(
        resource,
        name="Solar Patrol local pipeline output (provisional)",
        release_date=generated_at,
        description=(
            "Provisional local repository reference used for generated metadata. "
            "Replace it with the registered archive repository and public access URL."
        ),
        contact_id=contact_id,
    )
    _append_access_url(
        resource,
        name="Local Solar Patrol output directory",
        url=access_url,
        style="Listing",
        description="Local file URL; not a public distribution endpoint.",
    )
    resource.append(ET.Comment(
        " TODO: replace this provisional Repository with the public archive record. "
    ))
    return resource


def _resource_header(
        resource: ET.Element,
        *,
        name: str,
        release_date: datetime,
        description: str,
        contact_id: str,
        information_url: str | None = None,
) -> ET.Element:
    header = ET.SubElement(resource, _tag("ResourceHeader"))
    ET.SubElement(header, _tag("ResourceName")).text = name
    ET.SubElement(header, _tag("ReleaseDate")).text = _format_datetime(release_date)
    ET.SubElement(header, _tag("Description")).text = description
    contact = ET.SubElement(header, _tag("Contact"))
    ET.SubElement(contact, _tag("PersonID")).text = contact_id
    ET.SubElement(contact, _tag("Role")).text = "MetadataContact"
    if information_url:
        info = ET.SubElement(header, _tag("InformationURL"))
        ET.SubElement(info, _tag("Name")).text = "Observatory information"
        ET.SubElement(info, _tag("URL")).text = str(information_url)
    return header


def _append_access_url(
        parent: ET.Element,
        *,
        name: str,
        url: str,
        style: str | None = None,
        description: str | None = None,
) -> ET.Element:
    access_url = ET.SubElement(parent, _tag("AccessURL"))
    ET.SubElement(access_url, _tag("Name")).text = name
    ET.SubElement(access_url, _tag("URL")).text = url
    if style:
        ET.SubElement(access_url, _tag("Style")).text = style
    if description:
        ET.SubElement(access_url, _tag("Description")).text = description
    return access_url


def _append_temporal_description(parent: ET.Element, granules: list[_GranuleInfo]) -> None:
    temporal = ET.SubElement(parent, _tag("TemporalDescription"))
    span = ET.SubElement(temporal, _tag("TimeSpan"))
    ET.SubElement(span, _tag("StartDate")).text = _format_datetime(
        min(item.start for item in granules)
    )
    ET.SubElement(span, _tag("StopDate")).text = _format_datetime(
        max(item.stop for item in granules)
    )
    exposures = [
        item.exposure_seconds
        for item in granules
        if item.exposure_seconds is not None
    ]
    if exposures:
        low, high = min(exposures), max(exposures)
        if math.isclose(low, high, rel_tol=1e-9, abs_tol=1e-12):
            ET.SubElement(temporal, _tag("Exposure")).text = _duration(low)
        else:
            ET.SubElement(temporal, _tag("ExposureMin")).text = _duration(low)
            ET.SubElement(temporal, _tag("ExposureMax")).text = _duration(high)


def _append_parameter(
        parent: ET.Element,
        settings: SpaseProductSettings,
        observation: ObservationSetup,
        header: fits.Header,
) -> None:
    parameter = ET.SubElement(parent, _tag("Parameter"))
    ET.SubElement(parameter, _tag("Name")).text = settings.parameter_name
    if settings.parameter_key:
        ET.SubElement(parameter, _tag("ParameterKey")).text = settings.parameter_key
    description = settings.parameter_description or (
        "Pixel values from the Solar Patrol full-disc filter image."
        if settings.data_type != "polarimetric"
        else "Pixel values from a Solar Patrol polarimetric image product."
    )
    ET.SubElement(parameter, _tag("Description")).text = description
    units = settings.parameter_units or _header_text(header, "BUNIT")
    if units:
        ET.SubElement(parameter, _tag("Units")).text = units
    fill = _first_header_value(header, "BLANK", "FILLVAL", "FILLVALUE")
    if fill is not None:
        ET.SubElement(parameter, _tag("FillValue")).text = _text(fill)

    wave = ET.SubElement(parameter, _tag("Wave"))
    ET.SubElement(wave, _tag("WaveType")).text = "Photon"
    ET.SubElement(wave, _tag("WaveQuantity")).text = settings.wave_quantity or "Intensity"
    wavelength = _wavelength_angstrom(observation.instrument)
    bandpass = _bandpass_angstrom(observation.instrument)
    if wavelength is not None and bandpass is not None and bandpass > 0:
        wave_range = ET.SubElement(wave, _tag("WavelengthRange"))
        ET.SubElement(wave_range, _tag("Low")).text = _number(
            max(0.0, wavelength - bandpass / 2.0) / 10.0
        )
        ET.SubElement(wave_range, _tag("High")).text = _number(
            (wavelength + bandpass / 2.0) / 10.0
        )
        ET.SubElement(wave_range, _tag("Units")).text = "nm"


def _append_operating_span(
        parent: ET.Element, span: tuple[str, str | None]
) -> None:
    start, stop = span
    operating = ET.SubElement(parent, _tag("OperatingSpan"))
    ET.SubElement(operating, _tag("StartDate")).text = str(start)
    if stop:
        ET.SubElement(operating, _tag("StopDate")).text = str(stop)


def _append_publication_todos(root: ET.Element, settings: SpaseProductSettings) -> None:
    if not settings.naming_authority_registered:
        root.append(ET.Comment(
            " TODO: naming-authority token is provisional; register it before publication. "
        ))
    if not settings.access_base_url:
        root.append(ET.Comment(
            " TODO: configure the public repository URL before publishing; current access "
            "links use local file URLs. "
        ))


def _upsert_resource(root: ET.Element, resource: ET.Element) -> None:
    resource_id = resource.findtext(_tag("ResourceID"))
    for index, existing in enumerate(list(root)):
        if isinstance(existing.tag, str) and existing.findtext(_tag("ResourceID")) == resource_id:
            root.remove(existing)
            root.insert(index, resource)
            return
    root.append(resource)


def _upsert_collection_member(
        *,
        collection_root: ET.Element,
        numerical_data_id: str,
        resource_name: str,
) -> None:
    collection = collection_root.find(_tag("Collection"))
    if collection is None:
        raise ValueError("SPASE Collection resource is missing from its XML document.")
    for member in collection.findall(_tag("Member")):
        if member.findtext(_tag("MemberID")) == numerical_data_id:
            name = member.find(_tag("ResourceName"))
            if name is None:
                name = ET.SubElement(member, _tag("ResourceName"))
            name.text = resource_name
            return
    member = ET.SubElement(collection, _tag("Member"))
    ET.SubElement(member, _tag("ResourceName")).text = resource_name
    ET.SubElement(member, _tag("MemberID")).text = numerical_data_id


def _new_spase_root() -> ET.Element:
    root = ET.Element(
        _tag("Spase"),
        {
            "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation":
                f"{SPASE_NAMESPACE} {SPASE_SCHEMA_URL}"
        },
    )
    ET.SubElement(root, _tag("Version")).text = SPASE_VERSION
    return root


def _add_identity(
        resource: ET.Element, resource_id: str, naming_authority: str, resource_type: str
) -> None:
    ET.SubElement(resource, _tag("ResourceID")).text = resource_id
    ET.SubElement(resource, _tag("NamingAuthority")).text = naming_authority
    ET.SubElement(resource, _tag("ResourceType")).text = resource_type


def _instrument_resource_id(settings: SpaseProductSettings, instrument: Instrument) -> str:
    key = settings.instrument_name or instrument.code or instrument.name or settings.product_name
    return f"spase://{settings.naming_authority}/Instrument/{_resource_component(_text(key))}"


def _observatory_resource_id(settings: SpaseProductSettings, observatory: Observatory) -> str:
    key = observatory.name or observatory.display_name or "SolarPatrolSite"
    return f"spase://{settings.naming_authority}/Observatory/{_resource_component(_text(key))}"


def _contact_resource_id(settings: SpaseProductSettings) -> str:
    return f"spase://{settings.naming_authority}/Person/SolarPatrolMetadataContact"


def _dataset_resource_name(
        settings: SpaseProductSettings, start: datetime, stop: datetime
) -> str:
    return (
        f"{settings.product_name} ({_format_datetime(start)} to "
        f"{_format_datetime(stop)})"
    )


def _collection_name(settings: SpaseProductSettings) -> str:
    spectral = settings.spectral_range or settings.data_type.replace("_", " ")
    return f"Solar Patrol {spectral} full-disc data collection"


def _collection_description(settings: SpaseProductSettings) -> str:
    return (
        f"{_collection_name(settings)}. Each member NumericalData resource describes "
        "one pipeline run; every FITS output from that run is a Granule. Runs with "
        "different processing settings are separate members."
    )


def _dataset_description(
        settings: SpaseProductSettings,
        observation: ObservationSetup,
        calibration: Calibration | None,
) -> str:
    parts = [
        settings.description.strip(),
        f"This NumericalData resource represents one Solar Patrol pipeline run "
        f"({settings.data_type}); each FITS output is a Granule.",
    ]
    spectral = _instrument_spectral_description(observation.instrument)
    if spectral:
        parts.append(spectral)
    steps = _calibration_steps(calibration)
    if steps:
        parts.append("Applied processing: " + "; ".join(steps) + ".")
    return " ".join(parts)


def _observatory_description(observatory: Observatory) -> str:
    pieces = [
        _text(observatory.name),
        _text(observatory.institution),
        _text(observatory.department),
    ]
    description = "; ".join(piece for piece in pieces if piece)
    if not description:
        description = "Ground-based Solar Patrol observatory."
    if _angle_degrees(observatory.lat) is None:
        description += " Geographic coordinates are TODO."
    return description


def _instrument_description(
        instrument: Instrument,
        settings: SpaseProductSettings,
) -> str:
    details = [
        f"Telescope: {_text(instrument.telescope)}",
        f"Detector: {_text(instrument.detector)}",
        f"Filter: {_text(instrument.filter)}",
    ]
    wavelength_model = instrument.wavelength
    wavelength_name = _text(wavelength_model.name)
    if wavelength_name:
        details.append(f"Wavelength band: {wavelength_name}")
    pixel_scale = instrument.pixel_scale_arcsec
    if pixel_scale is not None:
        try:
            details.append(f"Nominal pixel scale: {_number(float(pixel_scale))} arcsec/pixel")
        except (TypeError, ValueError):
            pass
    spectral = _instrument_spectral_description(instrument)
    if spectral:
        details.append(spectral)
    details = [item for item in details if not item.endswith(": ")]
    return (
            f"{settings.instrument_type} used for Solar Patrol {settings.data_type} observations. "
            + "; ".join(details)
    )


def _instrument_spectral_description(instrument: Instrument) -> str | None:
    wavelength = _wavelength_angstrom(instrument)
    if wavelength is None:
        return None
    text = f"Central wavelength: {_number(wavelength)} Angstrom"
    bandpass = _bandpass_angstrom(instrument)
    if bandpass is not None:
        text += f"; bandpass width: {_number(bandpass)} Angstrom"
    return text + "."


def _instrument_keywords(instrument: Instrument) -> tuple[str, ...]:
    result: list[str] = []
    for value in (instrument.code, instrument.telescope, instrument.detector, instrument.filter):
        value = _text(value)
        if value and value not in result:
            result.append(value)
    return tuple(result)


def _calibration_identity(calibration: Calibration | None) -> dict[str, Any] | None:
    """Keep run IDs sensitive to correction settings, not image-array contents."""
    if calibration is None:
        return None
    frames = calibration.frames
    return {
        "dark_frame_loaded": bool(frames.has_dark),
        "flat_field_loaded": bool(frames.has_flat),
        "apply_derotation": bool(calibration.apply_derotation),
        "apply_ld_correction": bool(calibration.apply_ld_correction),
        "background_value": _jsonable(calibration.background_value),
        "fill_value": _jsonable(calibration.fill_value),
    }


def _calibration_steps(calibration: Calibration | None) -> list[str]:
    if calibration is None:
        return []
    steps: list[str] = []
    frames = calibration.frames
    has_dark = bool(frames.has_dark)
    has_flat = bool(frames.has_flat)
    if has_dark:
        steps.append("dark-frame correction")
    if has_flat:
        steps.append("flat-field correction")
    if bool(calibration.apply_ld_correction):
        steps.append("limb-darkening correction")
    if bool(calibration.apply_derotation):
        steps.append("solar derotation")
    if bool(calibration.apply_background_replacement):
        steps.append("off-disc background replacement")
    return steps


def _granule_info(record: ProcessGroupResult) -> _GranuleInfo:
    path = Path(record.fits_file.path)
    header = _read_relevant_header(path)
    exposure = _exposure_seconds(header)
    fallback = _as_utc(record.obs_time)
    begin = _header_time(header, "DATE-BEG") or _header_time(header, "DATE-OBS")
    end = _header_time(header, "DATE-END")
    center = (
            _header_time(header, "DATE-AVG")
            or _header_time(header, "DATE-MID")
            or fallback
    )
    if begin is None and end is None and exposure is not None:
        begin = center - timedelta(seconds=exposure / 2.0)
        end = center + timedelta(seconds=exposure / 2.0)
    elif begin is None and end is not None and exposure is not None:
        begin = end - timedelta(seconds=exposure)
    elif end is None and begin is not None and exposure is not None:
        end = begin + timedelta(seconds=exposure)
    begin = begin or center
    end = end or center
    if end < begin:
        begin = end = center
    return _GranuleInfo(record, begin, end, exposure, header)


def _read_relevant_header(path: Path) -> fits.Header:
    with fits.open(path, memmap=False) as hdul:
        merged = hdul[0].header.copy()
        keys = (
            "DATE-BEG", "DATE-OBS", "DATE-AVG", "DATE-MID", "DATE-END",
            "XPOSURE", "EXPTIME", "NSUMEXP", "TEXPOSUR", "BUNIT", "BLANK",
            "FILLVAL", "FILLVALUE",
        )
        for hdu in hdul[1:]:
            for key in keys:
                if key not in merged and key in hdu.header:
                    merged[key] = hdu.header[key]
        return merged


def _exposure_seconds(header: fits.Header) -> float | None:
    for key in ("XPOSURE", "EXPTIME"):
        value = _positive_float(header.get(key))
        if value is not None:
            if key == "EXPTIME":
                count = _positive_float(header.get("NSUMEXP"))
                if count and count > 1:
                    return value * count
            return value
    count = _positive_float(header.get("NSUMEXP"))
    single = _positive_float(header.get("TEXPOSUR"))
    if count and single:
        return count * single
    return None


def _header_time(header: fits.Header, key: str) -> datetime | None:
    value = header.get(key)
    if value is None:
        return None
    try:
        return _as_utc(Time(value, scale="utc").to_datetime(timezone=timezone.utc))
    except (TypeError, ValueError, OverflowError):
        return None


def _wavelength_angstrom(instrument: Instrument) -> float | None:
    return _quantity_value(instrument.wavelength.wavelength, u.AA)


def _bandpass_angstrom(instrument: Instrument) -> float | None:
    return _quantity_value(instrument.bandpass, u.AA)


def _quantity_value(value: object | None, unit: u.UnitBase) -> float | None:
    if value is None:
        return None
    try:
        converted = value.to_value(unit)
        if hasattr(converted, "__len__") and not isinstance(converted, str):
            if len(converted) != 1:
                return None
            converted = converted[0]
        number = float(converted)
        return number if math.isfinite(number) else None
    except (AttributeError, TypeError, ValueError, u.UnitConversionError):
        return None


def _angle_degrees(value: object | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value.to_value(u.deg)) if hasattr(value, "to_value") else float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, u.UnitConversionError):
        return None


def _length_meters(value: object | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value.to_value(u.m)) if hasattr(value, "to_value") else float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, u.UnitConversionError):
        return None


def _duration(seconds: float) -> str:
    return f"PT{_number(seconds)}S"


def _directory_access_url(path: Path | str, settings: SpaseProductSettings) -> str:
    if settings.access_base_url:
        return settings.access_base_url.rstrip("/") + "/"
    return Path(path).resolve().parent.as_uri().rstrip("/") + "/"


def _granule_url(path: Path | str, settings: SpaseProductSettings) -> str:
    if settings.access_base_url:
        return settings.access_base_url.rstrip("/") + "/" + quote(Path(path).name)
    return Path(path).resolve().as_uri()


def _granule_component(path: Path | str) -> str:
    full_path = str(Path(path).resolve())
    digest = sha256(full_path.encode("utf-8")).hexdigest()[:8]
    return f"{_resource_component(Path(path).stem)}-{digest}"


def _resource_component(value: str | None) -> str:
    value = (value or "item").strip()
    value = re.sub(r"[^A-Za-z0-9._~-]+", "_", value).strip("._-")
    return value or "item"


def _tag(name: str) -> str:
    return f"{{{SPASE_NAMESPACE}}}{name}"


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _format_datetime(value: datetime) -> str:
    text = _as_utc(value).isoformat(timespec="microseconds")[:-6]
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text + "Z"


def _number(value: float) -> str:
    return format(float(value), ".12g")


def _text(value: object | None) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"none", "null"} else text


def _get(value: object | None, name: str, default: Any = None) -> Any:
    if value is None:
        return default
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _header_text(header: fits.Header, key: str) -> str | None:
    return _text(header.get(key)) or None


def _first_header_value(header: fits.Header, *keys: str) -> Any:
    for key in keys:
        value = header.get(key)
        if value is not None:
            return value
    return None


def _positive_float(value: object | None) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def _jsonable(value: Any) -> Any:
    """Convert config models and Astropy values into stable JSON data."""
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return _format_datetime(value)
    if isinstance(value, Enum):
        return _jsonable(value.value)
    if isinstance(value, u.Quantity):
        return {"value": _jsonable(value.value), "unit": str(value.unit)}
    if hasattr(value, "as_dict") and callable(value.as_dict):
        return _jsonable(value.as_dict())
    if is_dataclass(value):
        return _jsonable(asdict(value))
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        items = [_jsonable(item) for item in value]
        return sorted(items, key=repr) if isinstance(value, set) else items
    if hasattr(value, "to_value") and hasattr(value, "unit"):
        return {"value": _jsonable(value.value), "unit": str(value.unit)}
    if hasattr(value, "value"):
        return _jsonable(value.value)
    return str(value)


def _write_xml(root: ET.Element, output_file: OutputFile) -> None:
    output_file.ensure_parent()
    temporary = output_file.path.with_name(
        f".{output_file.path.name}.{os.getpid()}.{uuid4().hex}.tmp"
    )
    try:
        ET.indent(root, space="  ")
        ET.ElementTree(root).write(
            temporary,
            encoding="UTF-8",
            xml_declaration=True,
            short_empty_elements=True,
        )
        temporary.replace(output_file.path)
        output_file.secure()
    finally:
        temporary.unlink(missing_ok=True)
