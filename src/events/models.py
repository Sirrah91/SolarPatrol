"""Event Models."""
from __future__ import annotations

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Self, Any

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.core.types import EventType, CadenceValue
from src.core.logging import get_logger

logger = get_logger("events.models")


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class EventPhase(str, Enum):
    QUIET = "quiet"
    PRECURSOR = "precursor"
    IMPULSIVE = "impulsive"
    DECAY = "decay"
    POST_DECAY = "post_decay"
    OTHER_PRECURSOR = "other_precursor"
    OTHER = "other"
    OTHER_POST_DECAY = "other_post_decay"

    @classmethod
    def flare_phases(cls) -> tuple[EventPhase, ...]:
        """Phases tracking the lifespan of a solar flare event."""
        return cls.QUIET, cls.PRECURSOR, cls.IMPULSIVE, cls.DECAY, cls.POST_DECAY

    @classmethod
    def non_flare_phases(cls) -> tuple[EventPhase, ...]:
        """Phases tracking baseline or non-flare timeline states."""
        return cls.QUIET, cls.OTHER_PRECURSOR, cls.OTHER, cls.OTHER_POST_DECAY


# ---------------------------------------------------------------------------
# EventLogEntry
# ---------------------------------------------------------------------------

@dataclass_model
class EventLogEntry(Serializable):
    start_time: datetime | None
    peak_time: datetime | None
    end_time: datetime | None
    event_type: EventType | None
    flare_class: str | None = None
    region_number: str | None = None
    coordinates: str | None = None
    sol_id: str | None = None

    # ------------------------------------------------------------------
    # Completeness
    # ------------------------------------------------------------------

    @property
    def is_complete(self) -> bool:
        """Require a peak for flares; other events need only start and end."""
        return (
                self.start_time is not None
                and self.end_time is not None
                and (self.event_type != "FL" or self.peak_time is not None)
        )

    # ------------------------------------------------------------------
    # Derived durations
    # ------------------------------------------------------------------

    @property
    def duration(self) -> timedelta | None:
        if self.start_time is None or self.end_time is None:
            return None
        return self.end_time - self.start_time

    @property
    def rise_duration(self) -> timedelta | None:
        if self.start_time is None or self.peak_time is None:
            return None
        return self.peak_time - self.start_time

    @property
    def decay_duration(self) -> timedelta | None:
        if self.peak_time is None or self.end_time is None:
            return None
        return self.end_time - self.peak_time

    # ------------------------------------------------------------------
    # Temporal predicates
    # ------------------------------------------------------------------

    def contains(self, dt: datetime) -> bool:
        """``True`` if *dt* falls within ``[start_time, end_time]``."""
        if self.start_time is None or self.end_time is None:
            return False
        return self.start_time <= dt <= self.end_time

    def overlaps(self, from_time: datetime, to_time: datetime) -> bool:
        """``True`` if the event overlaps ``[from_time, to_time]``."""
        if self.start_time is None or self.end_time is None:
            return False
        return self.start_time <= to_time and self.end_time >= from_time

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "start_time": self.start_time,
            "peak_time": self.peak_time,
            "end_time": self.end_time,
            "event_type": self.event_type,
            "flare_class": self.flare_class,
            "region_number": self.region_number,
            "coordinates": self.coordinates,
            "sol_id": self.sol_id,
        }

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def collect_errors(self) -> list[str]:
        """Return validation errors (empty list = valid)."""
        errors: list[str] = []
        if self.start_time is None:
            errors.append("missing start_time")
        if self.end_time is None:
            errors.append("missing end_time")
        if self.event_type == "FL" and self.peak_time is None:
            errors.append("flare without peak_time")
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.start_time > self.end_time
        ):
            errors.append("start_time > end_time")
        return errors

    @property
    def is_valid(self) -> bool:
        return len(self.collect_errors()) == 0


# ---------------------------------------------------------------------------
# EventArray  vectorised form of a list[EventLogEntry]
# ---------------------------------------------------------------------------

@dataclass_model
class EventArray(Serializable):
    """
    Vectorised representation of events for fast numpy operations.

    Build from a list of :class:`EventLogEntry` via :meth:`from_entries`.
    Unix timestamps are ``NaN`` when the provider datetime is ``None``.
    """
    start_unix: np.ndarray  # float64, shape (M,)
    peak_unix: np.ndarray
    end_unix: np.ndarray
    is_flare: np.ndarray  # bool, shape (M,)

    @classmethod
    def from_entries(cls, events: list[EventLogEntry]) -> Self:
        """Build an :class:`EventArray` from a list of event records."""

        def _ts(dt: datetime | None) -> float:
            return dt.timestamp() if dt is not None else float("nan")

        return cls(
            start_unix=np.array([_ts(e.start_time) for e in events], dtype=np.float64),
            peak_unix=np.array([_ts(e.peak_time) for e in events], dtype=np.float64),
            end_unix=np.array([_ts(e.end_time) for e in events], dtype=np.float64),
            is_flare=np.array([e.event_type == "FL" for e in events], dtype=bool),
        )


# ---------------------------------------------------------------------------
# EventInstruction
# ---------------------------------------------------------------------------

@dataclass_model
class EventInstruction(Serializable):
    event: EventLogEntry
    data_start: datetime | None
    data_end: datetime | None
    frame_count: int
    cadence_sec: CadenceValue
    instrument_code: str

    @property
    def sol_id(self) -> str | None:
        return self.event.sol_id

    @property
    def flare_class(self) -> str | None:
        return self.event.flare_class

    @property
    def data_duration(self) -> timedelta | None:
        if self.data_start is None or self.data_end is None:
            return None
        return self.data_end - self.data_start


# ---------------------------------------------------------------------------
# EventResult
# ---------------------------------------------------------------------------

@dataclass_model
class EventResult(Serializable):
    n_frames: int
    n_written: int
    output_path: Path | None
    best_time: datetime | None
    cadence_sec: CadenceValue
    sol_id: str | None
    skipped: bool
    note: str | None

    @property
    def is_successful(self) -> bool:
        return not self.skipped and self.n_written > 0

    @property
    def write_fraction(self) -> float:
        return self.n_written / self.n_frames if self.n_frames > 0 else 0.0


# ---------------------------------------------------------------------------
# HEKLoadResult
# ---------------------------------------------------------------------------

@dataclass_model
class HEKLoadResult(Serializable):
    """
    Result of loading or querying the HEK event table.
    """
    events: list[EventLogEntry]
    provider: str
    used_for_timing: bool = True
    failed: bool = False

    # ------------------------------------------------------------------
    # Basic stats
    # ------------------------------------------------------------------

    @property
    def count(self) -> int:
        return len(self.events)

    @property
    def is_valid(self) -> bool:
        return all(e.is_valid for e in self.events)

    @property
    def is_empty(self) -> bool:
        return len(self.events) == 0

    @property
    def is_failed(self) -> bool:
        """``True`` when the HEK fetch raised an exception."""
        return self.failed

    # ------------------------------------------------------------------
    # Timing gate
    # ------------------------------------------------------------------

    @property
    def timed_events(self) -> list[EventLogEntry]:
        return self.events if self.used_for_timing else []

    # ------------------------------------------------------------------
    # Collection operations
    # ------------------------------------------------------------------

    def filter_valid(self) -> Self:
        """Return a new HEKLoadResult containing only valid entries."""
        valid_events = [e for e in self.events if e.is_valid]
        dropped = len(self.events) - len(valid_events)
        if dropped:
            logger.warning(
                "Filtered out %d} invalid event(s) from provider '%s'.",
                dropped,
                self.provider
            )
        return type(self)(
            events=valid_events, provider=self.provider, used_for_timing=self.used_for_timing, failed=self.failed,
        )

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------

    def to_dataframe(self) -> pd.DataFrame:
        return pd.DataFrame(
            (e.to_dict() for e in self.events),
            columns=[
                "start_time", "peak_time", "end_time",
                "event_type", "flare_class",
                "region_number", "coordinates", "sol_id",
            ],
        )

    def as_dict(self) -> dict[str, Any]:
        """Truncate the heavy payload when exporting to config dictionaries."""
        return {
            "count": self.count,
            "provider": self.provider,
            "used_for_timing": self.used_for_timing,
            "failed": self.failed,
        }

    def __repr__(self) -> str:
        """Ensure parent multi-line inspections stay clean and brief."""
        return self.__str__()

    def __str__(self) -> str:
        return (
            f"HEKLoadResult(\n"
            f"    count={self.count},\n"
            f"    provider={self.provider!r},\n"
            f"    used_for_timing={self.used_for_timing!r},\n"
            f"    failed={self.failed!r}\n"
            f")"
        )

    def pretty(self) -> str:
        if not self.events:
            return "<empty>"

        with pd.option_context(
                "display.max_columns", None,
                "display.width", 200,
                "display.max_rows", None,
        ):
            return self.to_dataframe().to_string(index=False)

    def inline_str(self) -> str:
        """Return a compact summary line for pipeline log streams."""
        return (
            f"HEKLoadResult("
            f"count={self.count}, "
            f"provider={self.provider!r}, "
            f"used_for_timing={self.used_for_timing}, "
            f"failed={self.failed})"
        )
