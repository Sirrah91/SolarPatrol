"""Time-Based Grouping."""
from pathlib import Path
import numpy as np

from src.config.grouping import GroupingConfig
from src.core.numeric import nan_if_none
from src.core.logging import get_logger
from src.events.models import EventLogEntry, EventPhase
from src.grouping.filters import filter_valid_file_times, file_time_times
from src.grouping.models import FileTime, FlareGroup
from src.grouping.phases import assign_flare_phases

logger = get_logger("grouping.grouping")


def compute_flare_time_groups(
        file_times: list[FileTime],
        events: list[EventLogEntry],
        config: GroupingConfig,
) -> list[FlareGroup]:
    """
    Group filenames and times based on flare-aware cadence.

    Parameters
    ----------
   file_times : list[FileTime]
        Files with observation times.  Entries where ``time`` is ``None``
        are silently dropped before grouping.
    events : list[EventLogEntry]
        HEK events used for phase assignment (ignored in uniform mode).
    config : GroupingConfig
        Cadence settings.  When :attr:`~GroupingConfig.is_uniform` is
        ``True``, a single cadence is used for all phases.

    Returns
    -------
    list[FlareGroup]
        Each group carries its phase label, file list, and time boundaries.
    """
    # Drop entries with no valid observation time
    valid = filter_valid_file_times(file_times)
    if not valid:
        logger.warning("No files with valid observation times after filtering.")
        return []

    if config.is_uniform:
        if np.isnan(nan_if_none(config.dt_sec_all)):
            raise ValueError("Uniform grouping requested, but dt_sec_all is NaN or None.")

        logger.debug(f"Uniform grouping (dt={config.dt_sec_all}s).")
        return _uniform_groups(valid, config.dt_sec_all)

    phases = assign_flare_phases(file_time_times(valid), events, config)
    logger.debug(f"Phase-aware grouping across {len(valid)} files.")
    return _phase_aware_groups(valid, phases, config)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _make_group(
        files: list[Path],
        unix_times: list[float],
        *,
        phase: EventPhase,
        cadence: float | None,
) -> FlareGroup:
    return FlareGroup(
        files=files,
        times=unix_times,
        phase=phase.value,
        cadence=nan_if_none(cadence),
        start_time=min(unix_times),
        end_time=max(unix_times),
    )


def _uniform_groups(
        file_times: list[FileTime],
        dt_sec: float,
) -> list[FlareGroup]:
    """Group by a single fixed cadence with no phase awareness."""
    groups: list[FlareGroup] = []

    if np.isnan(nan_if_none(dt_sec)) or not file_times:
        return groups

    cur_files: list[Path] = [file_times[0].path]
    cur_times: list[float] = [file_times[0].time_unix]
    group_start = file_times[0].time

    for file_time in file_times[1:]:
        elapsed = (file_time.time - group_start).total_seconds()
        if elapsed >= dt_sec:
            groups.append(_make_group(cur_files, cur_times, phase=EventPhase.OTHER, cadence=dt_sec))
            cur_files, cur_times = [], []
            group_start = file_time.time

        cur_files.append(file_time.path)
        cur_times.append(file_time.time_unix)

    if cur_files:
        groups.append(_make_group(cur_files, cur_times, phase=EventPhase.OTHER, cadence=dt_sec))

    logger.debug(f"Uniform grouping: {len(groups)} groups from {len(file_times)} files.")
    return groups


def _phase_aware_groups(
        file_times: list[FileTime],
        phases: list[EventPhase],
        config: GroupingConfig,
) -> list[FlareGroup]:
    """Group by cadence + phase change."""
    groups: list[FlareGroup] = []

    if not file_times:
        return groups

    cur_files: list[Path] = [file_times[0].path]
    cur_times: list[float] = [file_times[0].time_unix]
    cur_phase = phases[0]
    group_start = file_times[0].time

    for file_time, phase in zip(file_times[1:], phases[1:]):
        c = nan_if_none(config.get_cadence(cur_phase))

        # If cadence is NaN/None, set to infinity so it groups by phase boundary only
        dt_required = c if (not np.isnan(c)) else float("inf")
        elapsed = (file_time.time - group_start).total_seconds()
        phase_change = (phase != cur_phase)

        if elapsed >= dt_required or phase_change:
            groups.append(_make_group(cur_files, cur_times, phase=cur_phase, cadence=c))
            cur_files, cur_times = [], []
            cur_phase, group_start = phase, file_time.time

        cur_files.append(file_time.path)
        cur_times.append(file_time.time_unix)

    if cur_files:
        groups.append(_make_group(cur_files, cur_times, phase=cur_phase, cadence=nan_if_none(config.get_cadence(cur_phase))))

    logger.debug(
        f"Phase-aware grouping: {len(groups)} groups from {len(file_times)} files."
    )
    return groups
