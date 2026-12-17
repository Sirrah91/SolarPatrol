from collections import defaultdict
from contextlib import contextmanager, nullcontext
from time import perf_counter
from typing import Iterator


class PipelineTimer:
    """Accumulates execution times for named pipeline stages."""

    def __init__(self) -> None:
        self.times: dict[str, float] = defaultdict(float)
        self.calls: dict[str, int] = defaultdict(int)

        self._paused_at: float | None = None
        self._paused_total: float = 0.0
        self._pause_depth: int = 0

    @contextmanager
    def section(self, name: str, count: int = 1) -> Iterator[None]:
        t0 = perf_counter()
        paused_before = self._paused_total

        try:
            yield
        finally:
            elapsed = perf_counter() - t0
            paused_during = self._paused_total - paused_before

            # If the section ends while paused, account for the active pause interval up to this point.
            if self._paused_at is not None:
                paused_during += perf_counter() - self._paused_at

            self.times[name] += elapsed - paused_during
            self.calls[name] += count

    def pause(self) -> None:
        """Pause timing."""
        if self._pause_depth == 0:
            self._paused_at = perf_counter()
        self._pause_depth += 1

    def resume(self) -> None:
        """Resume timing."""
        if self._pause_depth == 0:
            return

        self._pause_depth -= 1
        if self._pause_depth == 0 and self._paused_at is not None:
            self._paused_total += perf_counter() - self._paused_at
            self._paused_at = None

    @contextmanager
    def untimed(self) -> Iterator[None]:
        """Temporarily exclude a block from timing."""
        self.pause()
        try:
            yield
        finally:
            self.resume()

    def __str__(self) -> str:
        """Dynamically build a performance summary from whatever keys were measured."""
        if not self.times:
            return "\n=== PIPELINE TIMER: No telemetry data recorded ===\n"

        lines = ["\n--- PERFORMANCE BREAKDOWN (Dynamic Profiling) ---"]

        # Iterate over whatever stages were actually executed
        for name in sorted(self.times.keys()):
            total_time = self.times[name]
            total_items = self.calls[name]

            # Avoid division by zero if a section was yielded but zero count passed
            avg_time = total_time / total_items if total_items > 0 else 0.0

            lines.append(
                f"Stage: {name:<20} | Total Time: {total_time:>9.3f} s | "
                f"Items/Calls: {total_items:>6} | Avg: {avg_time:>8.4f} s/item"
            )

        lines.append("================================================\n")
        return "\n".join(lines)


def timed_section(timer: PipelineTimer | None, name: str, count: int = 1):
    """Return a timing context manager."""
    return timer.section(name, count=count) if timer is not None else nullcontext()


def untimed_section(timer: PipelineTimer | None):
    return timer.untimed() if timer is not None else nullcontext()
