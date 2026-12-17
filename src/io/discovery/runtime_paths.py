"""Runtime Path Discovery and Cloud Assessment Log.

Separates two concerns that were previously mixed in a single file:

    CloudAssessmentLog   per-file cloud scores persisted to disk
    RuntimePaths         host-specific paths discovered at startup
    discover_runtime_paths()   locates the log on the current host
"""
import os
from dataclasses import field
from pathlib import Path
from typing import Self

from src.clouds.models import CloudAnalysis, CloudMetrics, CloudScoreThresholds
from src.clouds.scoring import evaluate_cloud_score
from src.core.constants import PROJECT_DIR
from src.core.decorators import safe_call
from src.core.logging import get_logger
from src.core.models import Serializable
from src.core.decorators import dataclass_model
from src.paths.parsing import parse_path

logger = get_logger("io.discovery.runtime_paths")


# ---------------------------------------------------------------------------
# CloudLogEntry  disk record vs CloudAnalysis  computation result
#
# CloudAnalysis  (clouds/wcs.py)  is the live computation result.
#                                    metrics is always present (just computed).
# CloudLogEntry  (here)              is a parsed row from the assessment log.
#                                    metrics is None when the log only stored
#                                    the final score and not the raw criteria
#                                    (e.g. older log format).
# ---------------------------------------------------------------------------

def _parse_metrics(parts: list[str]) -> CloudMetrics | None:
    """
    Parse raw metric columns from a log row.

    Expected column order (after filepath and score):
        sun_visible  contrast_ratio  disk_coverage  disk_uniformity

    Returns ``None`` if fewer than 4 columns are present or parsing fails.
    """
    if len(parts) < 4:
        return None
    try:
        return CloudMetrics(
            sun_visible=parts[0].lower() in {"true", "1", "yes"},
            contrast_ratio=float(parts[1]),
            disk_coverage=float(parts[2]),
            disk_uniformity=float(parts[3]),
        )
    except (ValueError, IndexError):
        return None


@dataclass_model
class CloudLogEntry(Serializable):
    """
    Single row parsed from the cloud assessment log.

    Differs from :class:`~src.clouds.models.CloudAnalysis` in one field:
    ``metrics`` is ``None`` when the log only recorded the composite score
    (older log rows, or rows written without per-criterion columns).

    Use :meth:`from_analysis` to persist a freshly computed result.
    """
    score: float
    metrics: CloudMetrics | None = None

    @classmethod
    def from_analysis(cls, analysis: CloudAnalysis) -> Self:
        """
        Create a log entry from a live :class:`~src.clouds.models.CloudAnalysis`.

        Guarantees ``metrics`` is always populated when the entry originates
        from an in-process computation (as opposed to a legacy log row).
        """
        return cls(score=analysis.score, metrics=analysis.metrics)


# ---------------------------------------------------------------------------
# CloudAssessmentLog
# ---------------------------------------------------------------------------

@dataclass_model(frozen=False)
class CloudAssessmentLog(Serializable):
    """
    Per-file cloud assessment log maintained on disk.

    The log is a whitespace-delimited text file, one row per assessed file::

        /path/to/Capture_2025-05-11_05_57_32-00037.fits  2.35648775100708
        /path/to/Capture_2025-05-11_05_57_45-00038.fits  0.12  True  0.87  0.94  0.88

    Column layout:
        [0] filepath (absolute or relative)
        [1] composite cloud score (float)
        [2] sun_visible  (optional)
        [3] contrast_ratio (optional)
        [4] disk_coverage (optional)
        [5] disk_uniformity (optional)

    The cache is populated lazily on the first lookup and can be refreshed
    explicitly between groups during a long pipeline_OLD run.

    Not ``frozen`` because the ``_cache`` dict is mutated on load/refresh.
    """
    path: Path
    _cache: dict[str, CloudLogEntry] = field(
        default_factory=dict, init=False, repr=False
    )
    _basename_cache: dict[str, CloudLogEntry] = field(
        default_factory=dict, init=False, repr=False
    )

    def _extract_basename(self, path_str: str) -> str:
        """
        Extract the filename from a raw path string across OS platforms.

        Protected by @safe_call to ensure dirty/corrupted text lines
        don't crash the ingestion cache.
        """
        return path_str.replace("\\", "/").split("/")[-1]

    # ------------------------------------------------------------------
    # Cache management
    # ------------------------------------------------------------------

    def _load(self) -> None:
        """Parse the log file into the in-memory cache."""
        self._cache.clear()
        self._basename_cache.clear()
        text = self.path.read_text(encoding="utf-8")
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue

            filepath_str = parts[0]

            try:
                score = float(parts[1])
            except ValueError:
                logger.warning(f"Skipping malformed cloud log row: {line!r}")
                continue

            metrics = _parse_metrics(parts[2:])
            entry = CloudLogEntry(score=score, metrics=metrics)

            # Populate both hash tables simultaneously
            self._cache[filepath_str] = entry

            # Store by plain file name (e.g., "Capture_123.fits")
            basename = self._extract_basename(filepath_str)
            if basename:
                self._basename_cache[basename] = entry

    def refresh(self) -> None:
        """Re-read the log from disk - call between groups in a long run."""
        self._load()
        logger.debug(f"Cloud assessment log refreshed: {len(self._cache)} entries.")

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    @safe_call(default=None, logger=logger)
    def lookup(self, filepath: Path | str | None) -> CloudLogEntry | None:
        """
        Return the log entry for *filepath*, or ``None`` if not yet assessed.

        Matching strategy (in order):
        1. Exact string match against the stored path.
        2. Basename match  handles absolute vs relative path inconsistencies.
        """
        if filepath is None:
            return None

        if not self._cache:
            self._load()

        filepath_str = str(filepath)

        # 1. First Pass: Fast Exact Match
        entry = self._cache.get(filepath_str)
        if entry is not None:
            return entry

        # 2. Second Pass: Basename Match
        basename = filepath.name if isinstance(filepath, Path) else self._extract_basename(filepath_str)
        return self._basename_cache.get(basename)

    # ------------------------------------------------------------------
    # Refactored Individual Cloud Decision
    # ------------------------------------------------------------------

    def is_cloudy(
            self,
            filepath: Path | str,
            threshold: float,
            thresholds: CloudScoreThresholds | None = None,
    ) -> bool | None:
        """
        Determine whether a single file was assessed as cloudy.
        Still useful for on-the-fly individual checks.
        """
        filepath = parse_path(filepath)

        entry = self.lookup(filepath)
        if entry is None:
            return None  # not yet assessed

        score = self._get_effective_score(entry, thresholds)
        return score > threshold

    # ------------------------------------------------------------------
    # Score Evaluation Helper
    # ------------------------------------------------------------------

    def _get_effective_score(
            self,
            entry: CloudLogEntry,
            thresholds: CloudScoreThresholds | None = None
    ) -> float:
        """Calculate the final score, recalculating if new thresholds are provided."""
        if thresholds is not None and entry.metrics is not None:
            return evaluate_cloud_score(entry.metrics, thresholds)
        return entry.score

    def score(
            self,
            filepath: Path | str,
            thresholds: CloudScoreThresholds | None = None,
    ) -> float | None:
        entry = self.lookup(filepath)
        if entry is None:
            return None
        return self._get_effective_score(entry, thresholds)

    # ------------------------------------------------------------------
    # Batch Capabilities
    # ------------------------------------------------------------------

    @property
    def has_entries(self) -> bool:
        """Quick check to see if the cache contains any records."""
        return bool(self._cache)

    def get_logged_filenames(self) -> set[str]:
        """Return basenames of all files present in the assessment log."""
        if not self._cache:
            self._load()

        return set(self._basename_cache)

    def get_cloudy_filenames(
            self,
            threshold: float,
            thresholds: CloudScoreThresholds | None = None,
    ) -> set[str]:
        """
        Evaluate all cache records in a single pass and return a set of
        basenames that are classified as cloudy.
        """
        if not self._cache:
            self._load()

        cloudy_basenames = set()

        for basename, entry in self._basename_cache.items():
            score = self._get_effective_score(entry, thresholds)
            if score > threshold:
                cloudy_basenames.add(basename)

        return cloudy_basenames

    def sorted_entries(
            self,
            thresholds: CloudScoreThresholds | None = None,
    ) -> dict[str, CloudLogEntry]:
        """
        Return ``{filepath: entry}`` pairs from the cache sorted by effective
        score, ascending (lowest / least-cloudy first).

        Does not mutate ``_cache`` - call this after :meth:`refresh` any time
        you need a sorted view.
        """
        if not self._cache:
            self._load()

        return dict(
            sorted(
                self._cache.items(),
                key=lambda kv: self._get_effective_score(kv[1], thresholds),
            )
        )


# ---------------------------------------------------------------------------
# RuntimePaths
# ---------------------------------------------------------------------------

@dataclass_model
class RuntimePaths(Serializable):
    """
    Host-specific paths determined at pipeline_OLD startup.

    Currently holds only the cloud assessment log.  The fallback output
    directory is NOT stored here  it flows through
    :func:`~src.paths.output.resolve_output_directories` as a plain
    parameter, since it is a config/CLI concern, not a host-discovery one.
    """
    cloud_log: CloudAssessmentLog


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

def discover_runtime_paths() -> RuntimePaths:
    """
    Locate host-specific runtime resources needed by the pipeline.

    Cloud log resolution order:
    1. ``SOLAR_PATROL_CLOUD_LOG`` environment variable  set this once per
       machine in ``.bashrc``, a systemd unit, or equivalent.  If set but
       the path does not exist, raises immediately rather than silently
       falling back.
    2. ``<PROJECT_DIR>/cloud_log.txt``  used on development
       machines or fresh installs where no log has been configured.  The
       file is created automatically on first write (``open(..., "a")``),
       so its absence is not an error.

    Raises
    ------
    IOError
        If ``SOLAR_PATROL_CLOUD_LOG`` is set but points to a non-existent
        or invalid file.  A misconfigured explicit path is always an error;
        only the implicit fallback is allowed to be absent.
    """
    cloud_log_env = os.getenv("SOLAR_PATROL_CLOUD_LOG")

    if cloud_log_env:
        log_path = parse_path(cloud_log_env)
        logger.debug(f"Cloud log from environment: {log_path}")
    else:
        log_path = PROJECT_DIR / "cloud_log.txt"
        logger.warning(
            f"SOLAR_PATROL_CLOUD_LOG not set. Using fallback path: {log_path}"
        )

    return RuntimePaths(cloud_log=CloudAssessmentLog(path=log_path))
