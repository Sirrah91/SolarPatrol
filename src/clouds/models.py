"""Cloud Models."""
import math
from pathlib import Path
from typing import Self, TYPE_CHECKING

from src.core.models import Serializable
from src.core.types import Bounds
from src.core.decorators import dataclass_model

# Forward reference type hinting for static type checkers (like Mypy)
if TYPE_CHECKING:
    from src.io.discovery.runtime_paths import CloudLogEntry


@dataclass_model
class CloudMetrics(Serializable):
    """
    Raw metrics extracted from a solar fits_image.

    All four fields are set together by
    :func:`~src.clouds.analysis.compute_cloud_metrics`; NaN values indicate
    that the metric could not be computed (e.g. no disk detected).
    """
    sun_visible:     bool
    contrast_ratio:  float
    disk_coverage:   float
    disk_uniformity: float

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @property
    def is_valid(self) -> bool:
        """
        ``True`` if all numeric fields are finite (not NaN, not Inf).
        """
        return (
            math.isfinite(self.contrast_ratio)
            and math.isfinite(self.disk_coverage)
            and math.isfinite(self.disk_uniformity)
        )

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_tsv_fields(self) -> tuple[str, ...]:
        """
        Metric columns for a TSV log row (without filepath or score).

        Column order matches the ``CLOUD_FILE_COLUMNS`` definition in
        :mod:`src.clouds.persistence`::

            sun_visible, contrast_ratio, disk_coverage, disk_uniformity
        """
        return (
            str(self.sun_visible),
            f"{self.contrast_ratio:.6f}",
            f"{self.disk_coverage:.6f}",
            f"{self.disk_uniformity:.6f}",
        )


@dataclass_model
class CloudAnalysis(Serializable):
    """
    Full cloud analysis result: composite score + underlying raw metrics.

    The score ranges from ``0.0`` (perfectly clear) to ``> 3.0`` (no sun
    visible or severe obscuration) plus a continuous penalty term.  A score
    of ``math.inf`` signals invalid input (NaN metrics).
    """
    score:   float
    metrics: CloudMetrics

    # ------------------------------------------------------------------
    # Decision
    # ------------------------------------------------------------------

    def is_cloudy(self, threshold: float) -> bool:
        """
        ``True`` if the cloud score meets or exceeds *threshold*.

        Replaces ``cloud_score > config.clouds_threshold`` in
        :func:`~src.quality.evaluation._score_image`::

            if analysis.is_cloudy(config.clouds_threshold):
                return None
        """
        return self.score > threshold

    # ------------------------------------------------------------------
    # Validity
    # ------------------------------------------------------------------

    @property
    def is_valid(self) -> bool:
        """``True`` if score is finite and all underlying metrics are valid."""
        return math.isfinite(self.score) and self.metrics.is_valid

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_tsv_row(self, filepath: Path | str) -> str:
        """
        Serialise to a complete TSV row for the cloud assessment log.

        Replaces the standalone ``cloud_record_tsv`` function in
        :mod:`src.clouds.persistence`::

            appender.append(analysis.to_tsv_row(fits_path))

        Column layout::

            filepath  score  sun_visible  contrast_ratio  disk_coverage  disk_uniformity
        """
        fields = (str(filepath), f"{self.score:.6f}") + self.metrics.to_tsv_fields()
        return "\t".join(fields)

    @classmethod
    def from_log_entry(cls, log_entry: "CloudLogEntry") -> Self:
        """Rehydrate a CloudAnalysis instance from a historical CloudLogEntry.

        Leverages a localized runtime import block to fully isolate the domain
        data model from the underlying historical storage layout.
        """
        return cls(
            score=log_entry.score,
            metrics=log_entry.metrics,
        )


@dataclass_model
class CloudScoreThresholds(Serializable):
    """Thresholds used for cloud classification."""
    min_contrast: float
    contrast_bounds: Bounds
    coverage_bounds: Bounds
    uniformity_bounds_strict: Bounds
    uniformity_bounds_loose: Bounds
