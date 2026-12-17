"""Event Phase Assignment.

Assigns a phase to every observation time based on the configured event
windows. Flares use start, peak, and end times. Other events use start and
end times; a missing event type is treated as Other.

"""
import numpy as np
from datetime import datetime

from src.config.grouping import GroupingConfig
from src.core.logging import get_logger
from src.events.models import EventLogEntry, EventPhase

logger = get_logger("grouping.phases")

# Integer codes used internally to avoid repeated Enum lookups in the
# vectorized phase-assignment loop.
_QUIET = 0
_PRECURSOR = 1
_IMPULSIVE = 2
_DECAY = 3
_POST_DECAY = 4
_OTHER_PRECURSOR = 5
_OTHER = 6
_OTHER_POST_DECAY = 7

_INT_TO_PHASE = {
    _QUIET: EventPhase.QUIET,
    _PRECURSOR: EventPhase.PRECURSOR,
    _IMPULSIVE: EventPhase.IMPULSIVE,
    _DECAY: EventPhase.DECAY,
    _POST_DECAY: EventPhase.POST_DECAY,
    _OTHER_PRECURSOR: EventPhase.OTHER_PRECURSOR,
    _OTHER: EventPhase.OTHER,
    _OTHER_POST_DECAY: EventPhase.OTHER_POST_DECAY,
}

PhaseWindow = tuple[int, np.ndarray]


def _cadence_for_phase(config: GroupingConfig, phase: EventPhase) -> float:
    """Return a usable cadence, treating undefined values as infinity."""
    cadence = config.get_cadence(phase)
    if cadence is None or np.isnan(cadence):
        return float("inf")
    return float(cadence)


def _event_windows(
        event: EventLogEntry,
        unix_times: np.ndarray,
        config: GroupingConfig,
) -> tuple[PhaseWindow, ...]:
    """Build the active phase masks for one event."""
    if event.start_time is None or event.end_time is None:
        return ()

    start = event.start_time.timestamp()
    end = event.end_time.timestamp()

    if event.event_type == "FL":
        if event.peak_time is None:
            return ()

        peak = event.peak_time.timestamp()
        before = config.duration_before_event_sec
        after = config.duration_after_event_sec

        return (
            (
                _PRECURSOR,
                (unix_times >= start - before) & (unix_times < start),
            ),
            (
                _IMPULSIVE,
                (unix_times >= start) & (unix_times < peak),
            ),
            (
                _DECAY,
                (unix_times >= peak) & (unix_times < end),
            ),
            (
                _POST_DECAY,
                (unix_times >= end) & (unix_times <= end + after),
            ),
        )

    # Non-FL events, including entries with event_type=None, have no peak.
    before = config.duration_before_other_event_sec
    after = config.duration_after_other_event_sec

    return (
        (
            _OTHER_PRECURSOR,
            (unix_times >= start - before) & (unix_times < start),
        ),
        (
            _OTHER,
            (unix_times >= start) & (unix_times < end),
        ),
        (
            _OTHER_POST_DECAY,
            (unix_times >= end) & (unix_times <= end + after),
        ),
    )


def assign_flare_phases(
        times: list[datetime],
        events: list[EventLogEntry],
        config: GroupingConfig,
) -> list[EventPhase]:
    """
    Assign a phase to every timestamp.

    When event windows overlap, the phase with the smallest configured
    cadence wins. Timestamps outside all active event windows remain QUIET.

    The function iterates over events and uses NumPy masks over all
    timestamps, giving O(M*N) work for M events and N timestamps.

    Parameters
    ----------
    times : list[datetime]
        Observation timestamps, typically 10 k  100 k entries.
    events : list[EventLogEntry]
        Parsed HEK events.  Incomplete entries (``is_complete=False``) are
        silently skipped.
    config : GroupingConfig
        Cadence settings per phase and window extensions.

    Returns
    -------
    list[EventPhase]
        One phase per entry in *times*, same length.
    """
    if not times:
        return []

    n_times = len(times)

    # Convert once; each event's window masks then operate on this array.
    unix_times = np.fromiter(
        (time.timestamp() for time in times),
        dtype=np.float64,
        count=n_times,
    )

    # Derive cadence lookup from the same code-to-phase mapping used for
    # the final conversion. QUIET is included here for completeness, though
    # it has no event window and remains the fallback phase.
    cadence_by_code = {
        code: _cadence_for_phase(config, phase)
        for code, phase in _INT_TO_PHASE.items()
    }

    best_cadence = np.full(n_times, float("inf"), dtype=np.float64)
    best_phase = np.full(n_times, _QUIET, dtype=np.int8)

    for event in events:
        if not event.is_complete:
            continue

        for phase_code, mask in _event_windows(event, unix_times, config):
            cadence = cadence_by_code[phase_code]
            update = mask & (cadence < best_cadence)

            best_cadence[update] = cadence
            best_phase[update] = phase_code

    return [_INT_TO_PHASE[int(code)] for code in best_phase]
