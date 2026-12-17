import psutil
import os
import logging
import time

from src.core.constants import MAX_WORKERS_LIMIT
from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.core.logging import get_logger

logger = get_logger("core.resources")


# ---------------------------------------------------------------------------
# Resource snapshot
# ---------------------------------------------------------------------------

@dataclass_model
class SystemResources(Serializable):
    """Snapshot of current system resource availability."""

    free_memory_gb: float
    """Free (available) RAM in GiB."""

    total_memory_gb: float
    """Total installed RAM in GiB."""

    cpu_count: int
    """Number of logical CPU cores."""

    load_avg_1m: float
    """1-minute CPU load average (Unix only; 0.0 on Windows)."""

    idle_cpu_cores: float
    """Estimated number of idle cores: max(0, cpu_count - load_avg_1m)."""

    @property
    def memory_used_gb(self) -> float:
        return self.total_memory_gb - self.free_memory_gb

    @property
    def memory_fraction_used(self) -> float:
        if self.total_memory_gb == 0:
            return 0.0
        return self.memory_used_gb / self.total_memory_gb


def get_system_resources() -> SystemResources:
    """
    Return a snapshot of current system resource availability.

    Returns
    -------
    SystemResources
    """
    cpu_count = os.cpu_count() or 1

    # --- Memory ---
    vm = psutil.virtual_memory()
    free_memory_gb = vm.available / 1024 ** 3
    total_memory_gb = vm.total / 1024 ** 3

    # --- Load average ---
    try:
        load_avg_1m = os.getloadavg()[0]
    except (AttributeError, OSError):
        load_avg_1m = 0.0

    idle_cpu_cores = max(0.0, float(cpu_count) - load_avg_1m)

    return SystemResources(
        free_memory_gb=free_memory_gb,
        total_memory_gb=total_memory_gb,
        cpu_count=cpu_count,
        load_avg_1m=load_avg_1m,
        idle_cpu_cores=idle_cpu_cores,
    )


# ---------------------------------------------------------------------------
# Resource guard
# ---------------------------------------------------------------------------

def wait_for_resources(
        *,
        min_mem_gb: float = 2.0,
        min_idle_cores: float = 1.0,
        poll_interval: float = 10.0,
        timeout: float = 600.0,
        caller: str = "",
) -> None:
    """
    Block until sufficient free memory and CPU are available.

    If the timeout expires the function logs a warning and returns anyway so
    the pipeline_OLD is never permanently stalled by a resource check.

    Parameters
    ----------
    min_mem_gb : float, optional
        Minimum required free RAM in GiB.
    min_idle_cores : float, optional
        Minimum required idle CPU capacity.
    poll_interval : float, optional
        Seconds to sleep between resource checks.
    timeout : float, optional
        Maximum total wait time in seconds.
    caller : str, optional
        Label used in log messages to identify the caller.
    """
    tag = f"[{caller}] " if caller else ""
    start = time.monotonic()

    while True:
        res = get_system_resources()
        mem_ok = res.free_memory_gb >= min_mem_gb
        cpu_ok = res.idle_cpu_cores >= min_idle_cores

        if mem_ok and cpu_ok:
            return

        elapsed = time.monotonic() - start
        if elapsed >= timeout:
            logger.warning(
                "%sResource wait timed out after %.0fs (free=%.1f GB, idle_cores=%.1f). Proceeding anyway.",
                tag,
                elapsed,
                res.free_memory_gb,
                res.idle_cpu_cores
            )
            return

        logger.debug(
            "%sWaiting for resources: RAM %.1f/%.1f GB, idle cores %.1f/%.1f",
            tag,
            res.free_memory_gb,
            min_mem_gb,
            res.idle_cpu_cores,
            min_idle_cores
        )
        time.sleep(poll_interval)


# ---------------------------------------------------------------------------
# Dynamic worker count
# ---------------------------------------------------------------------------

def adjust_workers_for_resources(
        requested: int,
        *,
        mem_per_worker_gb: float = 0.3,
        reserve_cores: float = 1.0,
) -> int:
    """
    Reduce the requested worker count if resources are insufficient.

    Parameters
    ----------
    requested : int
        Number of workers the user asked for.
    mem_per_worker_gb : float, optional
        Estimated RAM consumed by each worker in GiB.
    reserve_cores : float, optional
        Number of CPU cores to leave free for the OS.

    Returns
    -------
    int
        Adjusted worker count (always >= 1).

    Examples
    --------
    >>> from concurrent.futures import ProcessPoolExecutor
    >>> workers = adjust_workers_for_resources(requested=8)
    >>> with ProcessPoolExecutor(max_workers=workers) as ex:
    ...     ...
    """
    res = get_system_resources()

    mem_limit = int(max(1.0, res.free_memory_gb / mem_per_worker_gb))
    core_limit = int(max(1.0, res.cpu_count - reserve_cores))

    adjusted = min(requested, mem_limit, core_limit, MAX_WORKERS_LIMIT)
    adjusted = int(max(1, adjusted))

    if adjusted < requested:
        logger.debug(
            f"Worker count reduced from %d → %d (RAM limit=%.1f, core limit=%.1f).",
            requested,
            adjusted,
            mem_limit,
            core_limit
        )

    return adjusted


def log_mem(
        label: str = "",
        logger_instance: logging.Logger | None = None,
        *,
        level: int = logging.DEBUG
) -> None:
    """
    Log current memory usage using the provided logger.

    Parameters
    ----------
    label : str
        Descriptive label for the log entry.
    logger_instance : logging.Logger, optional
        The logger instance to use. If None, defaults to 'core.utils'.
    level : int
        Logging level (default is DEBUG).
    """
    if logger_instance is None:
        logger_instance = logger

    process = psutil.Process(os.getpid())
    mem_mb = process.memory_info().rss / 1024 / 1024

    message = f"Memory usage: {mem_mb:.2f} MB"
    if label:
        message += f" | {label}"

    logger_instance.log(level, message)
