from math import isnan
from argparse import Namespace
from typing import Self, Iterable

from src.grouping.constants import (
    DT_SEC_QUIET_DEFAULT,
    DT_SEC_PRECURSOR_DEFAULT,
    DT_SEC_IMPULSIVE_DEFAULT,
    DT_SEC_DECAY_DEFAULT,
    DT_SEC_POST_DECAY_DEFAULT,
    DURATION_BEFORE_EVENT_DEFAULT,
    DURATION_AFTER_EVENT_DEFAULT,
    DT_SEC_PRECURSOR_OTHER_DEFAULT,
    DT_SEC_OTHER_DEFAULT,
    DT_SEC_POST_DECAY_OTHER_DEFAULT,
    DURATION_BEFORE_EVENT_OTHER_DEFAULT,
    DURATION_AFTER_EVENT_OTHER_DEFAULT
)
from src.events.models import EventPhase
from src.config.base import BaseConfig
from src.core.decorators import dataclass_model
from src.core.numeric import nan_if_none
from src.core.types import CadenceValue, EventType


@dataclass_model
class GroupingConfig(BaseConfig):
    """Cadence settings for flare-phase-aware fits_image grouping."""

    # Global override
    dt_sec_all: float = float("nan")

    # Phase-specific cadences (in seconds)
    dt_sec_quiet: float = DT_SEC_QUIET_DEFAULT

    dt_sec_precursor: float = DT_SEC_PRECURSOR_DEFAULT
    dt_sec_impulsive: float = DT_SEC_IMPULSIVE_DEFAULT
    dt_sec_decay: float = DT_SEC_DECAY_DEFAULT
    dt_sec_post_decay: float = DT_SEC_POST_DECAY_DEFAULT

    dt_sec_precursor_other: float = DT_SEC_PRECURSOR_OTHER_DEFAULT
    dt_sec_other: float = DT_SEC_OTHER_DEFAULT
    dt_sec_post_decay_other: float = DT_SEC_POST_DECAY_OTHER_DEFAULT

    # Event window extensions
    duration_before_event_sec: float = DURATION_BEFORE_EVENT_DEFAULT
    duration_after_event_sec: float = DURATION_AFTER_EVENT_DEFAULT

    duration_before_other_event_sec: float = DURATION_BEFORE_EVENT_OTHER_DEFAULT
    duration_after_other_event_sec: float = DURATION_AFTER_EVENT_OTHER_DEFAULT

    def __post_init__(self) -> None:
        self._normalise()

    def _normalise(self) -> None:
        if self.is_uniform:
            value = float(self.dt_sec_all)
            for field in self._fields(self):
                if field.name.startswith("dt_sec_"):
                    object.__setattr__(self, field.name, value)
            return

        for field in self._fields(self):
            current = getattr(self, field.name, float("nan"))
            if not self.is_defined(current):  # removes negative cadences
                current = float("nan")
            object.__setattr__(self, field.name, nan_if_none(current))

    @classmethod
    def uniform(cls, dt_sec: float) -> Self:
        """Set all time intervals to a single uniform value."""
        return cls(dt_sec_all=dt_sec)

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        """Parse timing settings from CLI arguments."""

        # Check if global override is set and valid (not nan)
        dt_all_val = nan_if_none(getattr(args, "dt_sec_all", float("nan")))

        # If dt_sec_all is provided and NOT nan, use uniform mode
        if nan_if_none(dt_all_val) >= 0.0:
            return cls.uniform(dt_all_val)

        # Otherwise, parse individual values
        return cls(
            dt_sec_all=dt_all_val,
            dt_sec_quiet=nan_if_none(getattr(args, "dt_sec_quiet", DT_SEC_QUIET_DEFAULT)),
            dt_sec_precursor=nan_if_none(getattr(args, "dt_sec_precursor", DT_SEC_PRECURSOR_DEFAULT)),
            dt_sec_impulsive=nan_if_none(getattr(args, "dt_sec_impulsive", DT_SEC_IMPULSIVE_DEFAULT)),
            dt_sec_decay=nan_if_none(getattr(args, "dt_sec_decay", DT_SEC_DECAY_DEFAULT)),
            dt_sec_post_decay=nan_if_none(getattr(args, "dt_sec_post_decay", DT_SEC_POST_DECAY_DEFAULT)),
            duration_before_event_sec=nan_if_none(getattr(args, "duration_before_event_sec", DURATION_BEFORE_EVENT_DEFAULT)),
            duration_after_event_sec=nan_if_none(getattr(args, "duration_after_event_sec", DURATION_AFTER_EVENT_DEFAULT)),
            dt_sec_precursor_other=nan_if_none(getattr(args, "dt_sec_precursor_other", DT_SEC_PRECURSOR_OTHER_DEFAULT)),
            dt_sec_other=nan_if_none(getattr(args, "dt_sec_other", DT_SEC_OTHER_DEFAULT)),
            dt_sec_post_decay_other=nan_if_none(getattr(args, "dt_sec_post_decay_other", DT_SEC_POST_DECAY_OTHER_DEFAULT)),
            duration_before_other_event_sec=nan_if_none(getattr(args, "duration_before_other_event_sec", DURATION_BEFORE_EVENT_OTHER_DEFAULT)),
            duration_after_other_event_sec=nan_if_none(getattr(args, "duration_after_other_event_sec", DURATION_AFTER_EVENT_OTHER_DEFAULT)),
        )

    def _get_valid_cadences(self, phases: Iterable[EventPhase]) -> list[float]:
        """Collect all defined cadence values for the requested operational phases."""
        return [
            cadence
            for p in phases
            if self.is_defined((cadence := self.get_cadence(p)))
        ]

    def all_phases_have_equal_cadence(self, phases: Iterable[EventPhase]) -> bool:
        """Check if all given phases share a matching, valid (non-NaN) cadence value."""
        return len(set(self._get_valid_cadences(phases))) <= 1

    def get_event_cadence(self, event_type: EventType | None) -> CadenceValue:
        """Evaluate the active operational cadence indicator according to the configured state matrix."""
        # 1. Global Override Check
        if self.is_uniform:
            return float(self.dt_sec_all)

        # 2. Unknown Check: if all map values are undefined or unknown eventy_type
        if all(not self.is_defined(v) for v in self._mapping.values()):
            return "unknown"

        if event_type is None:
            return "unknown"

        # 3. Branch by Event Type Context
        target_phases = EventPhase.flare_phases() if event_type == "FL" else EventPhase.non_flare_phases()

        if self.all_phases_have_equal_cadence(target_phases):
            valid_cadences = self._get_valid_cadences(target_phases)

            if valid_cadences:
                return float(valid_cadences[0])

        return "adaptive"

    def is_defined(self, dt_sec: float) -> bool:
        """``True`` when dt_sec is a positive number."""
        return nan_if_none(dt_sec) >= 0.0

    @property
    def is_uniform(self) -> bool:
        """``True`` when the global ``dt_sec_all`` override is active."""
        return self.is_defined(self.dt_sec_all)

    @property
    def min_cadence(self) -> float:
        """Returns the smallest valid cadence defined in this config."""
        finite_values = [v for v in self.values() if self.is_defined(v)]

        if not finite_values:
            return float("inf")

        return min(finite_values)

    @property
    def fast_time_extraction(self) -> bool:
        """True if filename parsing is sufficient for timing (all cadences >= 1s)."""
        return all(v >= 1.0 for v in self.values() if self.is_defined(v))

    @property
    def _mapping(self) -> dict[EventPhase, float]:
        """Internal mapping of EventPhase enums to their configured cadence values."""
        return {
            EventPhase.QUIET: self.dt_sec_quiet,
            EventPhase.PRECURSOR: self.dt_sec_precursor,
            EventPhase.IMPULSIVE: self.dt_sec_impulsive,
            EventPhase.DECAY: self.dt_sec_decay,
            EventPhase.POST_DECAY: self.dt_sec_post_decay,
            EventPhase.OTHER_PRECURSOR: self.dt_sec_precursor_other,
            EventPhase.OTHER: self.dt_sec_other,
            EventPhase.OTHER_POST_DECAY: self.dt_sec_post_decay_other,
        }

    def get_cadence(self, phase: EventPhase) -> float | None:
        """Retrieve the cadence for a specific EventPhase."""
        if phase not in self._mapping:
            return None

        dt = self._mapping.get(phase)

        if not self.is_defined(dt):
            return float("nan")

        return float(dt)

    def collect_errors(self) -> list[str]:
        errors: list[str] = []

        for field_name, value in self.items():
            numeric = nan_if_none(value)
            valid_or_unset = self.is_defined(numeric) or isnan(numeric)
            if not valid_or_unset:
                errors.append(f"Invalid flare-timing value: {field_name!r} = {value!r}")

        return errors

    def validate(self) -> None:
        """Raise error if timing values are invalid (negative or None)."""
        errors = self.collect_errors()

        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
