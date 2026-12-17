"""Pipeline Result Models."""
from dataclasses import field
from datetime import datetime
from typing import Literal

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.paths.output import OutputFile


@dataclass_model
class ProcessGroupResult(Serializable):
    """Result of processing a single time group."""
    fits_file:     OutputFile
    jpg_file:      OutputFile | None
    obs_time:      datetime
    quality_score: float
    cloud_score:   float

    @property
    def stem(self) -> str:
        """Bare filename stem (no extension) of the FITS output."""
        return self.fits_file.path.stem


@dataclass_model
class PipelineRunResult(Serializable):
    """
    Summary of a complete Solar Patrol pipeline run.

    Replaces the untyped ``dict | None | str`` previously returned by
    ``process_solar_patrol_data``.
    """
    status:       Literal["completed", "no_files", "no_groups", "no_valid_images", "requested_break", "manual_time_selection"]
    total_groups: int
    successful:   int
    records:      list[ProcessGroupResult] = field(default_factory=list)
    video_file:   OutputFile | None = None
    txt_file:     OutputFile | None = None

    @property
    def n_skipped(self) -> int:
        return self.total_groups - self.successful

    @property
    def is_empty(self) -> bool:
        return self.successful == 0
