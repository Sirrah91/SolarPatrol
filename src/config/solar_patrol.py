"""Master Configuration for Solar Patrol.

Location: src/config/solar_patrol.py
"""
from argparse import Namespace
from dataclasses import field
from datetime import datetime
from pathlib import Path
from typing import Self

from src.config.base import BaseConfig
from src.config.calibration import CalibrationConfig
from src.config.clouds import CloudConfig
from src.config.event import EventConfig
from src.config.figure import FigureConfig
from src.config.grouping import GroupingConfig
from src.config.io import InputConfig, OutputConfig, FitsFormatConfig
from src.config.masks import MaskConfig
from src.config.video import VideoConfig
from src.core.constants import (
    MAX_WORKERS_DEFAULT,
    MAX_WORKERS_LIMIT,
    START_INDEX_DEFAULT,
    TARGET_SHAPE,
    USE_FAST_ALGORITHMS_DEFAULT,
)
from src.core.logging import get_logger
from src.quality.constants import SHARPNESS_METHOD_DEFAULT
from src.core.decorators import dataclass_model
from src.core.typing import as_literal, as_typed_tuple
from src.core.parsing import parse_optional_int
from src.core.types import ProcessingMode, SharpnessMethod
from src.events.models import EventPhase
from src.solar.models.descriptor import ObservationSetup
from src.time.parsing import parse_datetime

logger = get_logger("config.solar_data")


@dataclass_model
class SolarPatrolConfig(BaseConfig):
    """Master configuration for the Solar Patrol pipeline."""

    # --- Observation description
    observation: ObservationSetup

    # --- Time range ---
    from_time: datetime | None = None
    to_time: datetime | None = None

    # --- Mode ---
    mode: ProcessingMode = "event"

    # --- Performance ---
    use_fast_algorithms: bool = USE_FAST_ALGORITHMS_DEFAULT
    max_workers: int = MAX_WORKERS_DEFAULT

    # --- Frame selection ---
    start_from_index: int = START_INDEX_DEFAULT
    max_input_frames: int | None = None

    # --- Image processing ---
    target_shape: tuple[int, int] = TARGET_SHAPE
    sharpness_method: SharpnessMethod = SHARPNESS_METHOD_DEFAULT

    # --- Pipeline switches ---
    delete_raw_data: bool = False
    upload_to_swesnet: bool = False

    # --- Header ---
    header_update_json: dict | None = None

    # --- Sub-configs ---
    input: InputConfig = field(default_factory=InputConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    fits_format: FitsFormatConfig = field(default_factory=FitsFormatConfig)
    calibration: CalibrationConfig = field(default_factory=CalibrationConfig)
    clouds: CloudConfig = field(default_factory=CloudConfig)
    mask: MaskConfig = field(default_factory=MaskConfig)
    timing: GroupingConfig = field(default_factory=GroupingConfig)
    event: EventConfig = field(default_factory=EventConfig)
    figure: FigureConfig = field(default_factory=FigureConfig)
    video: VideoConfig = field(default_factory=VideoConfig)

    def __post_init__(self) -> None:
        self.validate()

        if self.max_workers > MAX_WORKERS_LIMIT:
            logger.warning(
                "max_workers=%d exceeds limit (%d); clamping to %d.",
                self.max_workers,
                MAX_WORKERS_LIMIT,
                MAX_WORKERS_LIMIT
            )
            object.__setattr__(self, "max_workers", MAX_WORKERS_LIMIT)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        return cls(
            observation=getattr(args, "observation"),
            from_time=parse_datetime(getattr(args, "from_time", None)),
            to_time=parse_datetime(getattr(args, "to_time", None)),
            mode=as_literal(getattr(args, "mode", "unknown"), ProcessingMode),  # raise error for unknown
            use_fast_algorithms=bool(getattr(args, "use_fast_algorithms", USE_FAST_ALGORITHMS_DEFAULT)),
            max_workers=int(getattr(args, "max_workers", MAX_WORKERS_DEFAULT)),
            start_from_index=int(getattr(args, "start_from_index", 1)),
            max_input_frames=parse_optional_int(getattr(args, "max_input_frames", None)),
            target_shape=as_typed_tuple(getattr(args, "target_shape", TARGET_SHAPE), int, n=2),
            sharpness_method=as_literal(getattr(args, "sharpness_method", SHARPNESS_METHOD_DEFAULT), SharpnessMethod),
            delete_raw_data=bool(getattr(args, "delete_raw_data", False)),
            upload_to_swesnet=bool(getattr(args, "upload_to_swesnet", False)),
            header_update_json=getattr(args, "header_update_json", None),
            input=InputConfig.from_args(args),
            output=OutputConfig.from_args(args),
            fits_format=FitsFormatConfig.from_args(args),
            calibration=CalibrationConfig.from_args(args),
            clouds=CloudConfig.from_args(args),
            mask=MaskConfig.from_args(args),
            timing=GroupingConfig.from_args(args),
            event=EventConfig.from_args(args),
            figure=FigureConfig.from_args(args),
            video=VideoConfig.from_args(args),
        )

    # ------------------------------------------------------------------
    # I/O Path Shortcuts
    # ------------------------------------------------------------------
    @property
    def data_dir(self) -> Path:
        """Shortcut to the input data directory."""
        return self.input.data_dir

    @property
    def output_dir(self) -> Path:
        """Shortcut to the primary output directory."""
        return self.output.output_dir

    # ------------------------------------------------------------------
    # Mode predicates
    # ------------------------------------------------------------------

    @property
    def is_event_mode(self) -> bool:
        return self.mode == "event"

    @property
    def has_time_filter(self) -> bool:
        return self.from_time is not None or self.to_time is not None

    @property
    def fast_time_extraction(self) -> bool:
        return self.use_fast_algorithms or self.timing.fast_time_extraction

    # ------------------------------------------------------------------
    # HEK logic
    # ------------------------------------------------------------------

    @property
    def needs_hek_information(self) -> bool:
        return not self.should_ignore_hek

    @property
    def should_query_hek(self) -> bool:
        return self.needs_hek_information and not self.event.uses_local_table

    @property
    def should_ignore_hek(self) -> bool:
        """Determine if external HEK event metadata queries can be skipped entirely."""
        et = set(self.event.event_types)
        only_fl_requested = et == {"FL"}
        only_other_requested = "FL" not in et

        all_flare_equal = self.timing.all_phases_have_equal_cadence(EventPhase.flare_phases())
        all_other_equal = self.timing.all_phases_have_equal_cadence(EventPhase.non_flare_phases())

        return (
                (all_flare_equal and all_other_equal)
                or (only_fl_requested and all_flare_equal)
                or (only_other_requested and all_other_equal)
        )

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def collect_errors(self) -> list[str]:
        errors: list[str] = []
        if self.from_time and self.to_time and self.from_time > self.to_time:
            errors.append(f"from_time > to_time")
        if self.max_workers <= 0:
            errors.append(f"max_workers must be positive, got {self.max_workers!r}")
        if self.start_from_index < 1:
            errors.append(f"start_from_index must be >= 1, got {self.start_from_index!r}")
        ny, nx = self.target_shape
        if ny <= 0 or nx <= 0:
            errors.append(f"target_shape must be positive, got {self.target_shape!r}")
        return errors

    def validate(self) -> None:
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
