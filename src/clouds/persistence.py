"""Cloud Log Persistence."""
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Self

from filelock import FileLock

from src.clouds.models import CloudAnalysis
from src.core.logging import get_logger
from src.paths.parsing import parse_path

logger = get_logger("clouds.persistence")

# Column order for the TSV log file  must match CloudAnalysis.to_tsv_row
CLOUD_FILE_COLUMNS = [
    "filename",
    "stored_score",
    "sun_visible",
    "contrast_ratio",
    "disk_coverage",
    "disk_uniformity",
]


# ---------------------------------------------------------------------------
# Parallel-safe writer
# ---------------------------------------------------------------------------

class CloudFileAppender:
    """
    High-performance, parallel-safe cloud log appender with batching.

    Holds one open file handle for the lifetime of the context and batches
    writes in memory, flushing to disk (under a ``FileLock``) when the
    buffer reaches *flush_threshold* lines or on ``close()``.

    Usage::

        with CloudFileAppender(cloud_log_file) as appender:
            appender.append_analysis(fits_path, analysis)
    """

    def __init__(self, cloud_log_file: Path | str, *, flush_threshold: int = 50):
        self.cloud_flag_file = parse_path(cloud_log_file)
        self.lock_path = self.cloud_flag_file.with_suffix(
            self.cloud_flag_file.suffix + ".lock"
        )
        self.flush_threshold = flush_threshold

        self._buffer: list[str] = []
        self._buffer_lock: threading.Lock = threading.Lock()

        self.cloud_flag_file.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.cloud_flag_file.open("a", encoding="utf-8")

        # Instantiate the reading log instance dynamically using the identical file path
        from src.io.discovery.runtime_paths import CloudAssessmentLog
        self._reader_log = CloudAssessmentLog(path=self.cloud_flag_file)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def append(self, line: str) -> None:
        """Append a pre-formatted line; flush if threshold is reached."""
        with self._buffer_lock:
            self._buffer.append(line + "\n")
            if len(self._buffer) >= self.flush_threshold:
                self._flush_locked()

    def append_analysis(self, filepath: Path | str, analysis: CloudAnalysis) -> None:
        """
        Serialise *analysis* and append it in one call.

        Replaces the two-step pattern at every call site::

            # before
            line = cloud_record_tsv(fits_path, analysis)
            appender.append(line)

            # after
            appender.append_analysis(fits_path, analysis)
        """
        self.append(analysis.to_tsv_row(parse_path(filepath)))

    def flush(self) -> None:
        """Force-flush remaining buffer to disk."""
        with self._buffer_lock:
            self._flush_locked()

    def close(self) -> None:
        """Flush remaining buffer and close the file handle."""
        self.flush()
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def lookup_analysis(self, filepath: Path) -> CloudAnalysis | None:
        """Look up a cached fits_image analysis profile if it exists in the active log footprint."""
        from src.clouds.models import CloudAnalysis

        entry = self._reader_log.lookup(filepath)
        if entry is None:
            return None

        return CloudAnalysis(score=entry.score, metrics=entry.metrics)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _flush_locked(self) -> None:
        """Flush buffer to disk under the inter-process lock."""
        if not self._buffer:
            return
        with FileLock(self.lock_path):
            data = "".join(self._buffer)
            self._fh.write(data)
            self._fh.flush()
        self._buffer.clear()


@contextmanager
def optional_cloud_appender(
        cloud_flag_file: Path | str | None,
        *,
        flush_threshold: int = 100,
) -> Iterator[CloudFileAppender | None]:
    """
    Context manager that yields a :class:`CloudFileAppender` or ``None``.

    Use when the cloud log path may legitimately be absent (e.g. quick
    test runs)::

        with optional_cloud_appender(config.cloud_flag_file) as appender:
            process(fits_image, cloud_appender=appender)
    """
    if not cloud_flag_file:
        yield None
        return


    try:
        with CloudFileAppender(
            parse_path(cloud_flag_file),
            flush_threshold=flush_threshold,
        ) as app:
            yield app
    except OSError as exc:
        logger.warning(
            "Unable to open cloud log %s (%s). Cloud logging disabled.",
            cloud_flag_file,
            exc
        )
        yield None
