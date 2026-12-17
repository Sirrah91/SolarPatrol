"""Grouping Models."""
from __future__ import annotations

from dataclasses import field
from datetime import datetime
from pathlib import Path
from typing import Self

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.paths.parsing import parse_path
from src.time.parsing import parse_datetime


# ---------------------------------------------------------------------------
# FileTime  unified file + observation-time carrier
# ---------------------------------------------------------------------------

@dataclass_model
class FileTime(Serializable):
    """
    A single FITS file paired with its observation time.

    ``time`` is ``None`` when extraction failed (malformed filename and no
    readable FITS header).  Use :meth:`filter_valid` to drop those entries
    before passing the list to grouping or quality functions.
    """
    path: Path
    time: datetime | None

    @property
    def is_valid(self) -> bool:
        """Whether a valid observation time is available."""
        return self.time is not None

    @property
    def time_unix(self) -> float:
        """Unix timestamp  raises ``ValueError`` if ``time`` is ``None``."""
        if self.time is None:
            raise ValueError(f"FileTime has no observation time: {self.path}")
        return self.time.timestamp()

    # ------------------------------------------------------------------
    # Collection helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_lists(
            cls,
            paths: list[Path | str],
            times: list[datetime | None],
    ) -> list[Self]:
        """Zip two parallel lists into ``list[FileTime]``."""
        if len(paths) != len(times):
            raise ValueError(
                f"paths ({len(paths)}) and times ({len(times)}) must be the same length."
            )
        return [cls(path=parse_path(p), time=parse_datetime(t)) for p, t in zip(paths, times)]


# ---------------------------------------------------------------------------
# FlareGroup
# ---------------------------------------------------------------------------

@dataclass_model
class FlareGroup(Serializable):
    """Single group of images associated with a specific flare phase."""
    files: list[Path]
    times: list[float]  # Unix timestamps
    phase: str
    cadence: float
    start_time: float
    end_time: float
    count: int = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "count", len(self.files))

    def __len__(self) -> int:
        """Return the number of files in this group."""
        return self.count

    # ------------------------------------------------------------------
    # Derived
    # ------------------------------------------------------------------

    @property
    def duration_sec(self) -> float:
        return self.end_time - self.start_time

    @property
    def phase_enum(self):
        from src.events.models import EventPhase
        return EventPhase(self.phase)

    # ------------------------------------------------------------------
    # Type conversions
    # ------------------------------------------------------------------

    def observation_times(self) -> list[datetime]:
        """Return group times as ``list[datetime]`` (UTC)."""
        return [datetime.utcfromtimestamp(t) for t in self.times]

    def as_file_times(self) -> list[FileTime]:
        """Convert to ``list[FileTime]`` for quality scoring."""
        return [
            FileTime(path=parse_path(f), time=datetime.utcfromtimestamp(t))
            for f, t in zip(self.files, self.times)
        ]
