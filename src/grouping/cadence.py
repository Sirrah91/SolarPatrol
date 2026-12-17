"""Cadence Rules."""
from src.config.grouping import GroupingConfig
from src.events.models import EventPhase


def get_cadence_for_phase(
        config: GroupingConfig,
        phase: EventPhase | None
) -> float | None:
    """
    Retrieve the cadence (dt) for a specific flare phase.

    Returns None if:
    - phase is None
    - The configured value for the phase is NaN
    - The phase is unknown
    """
    if phase is None:
        return None

    # Delegate to the Config's internal logic to ensure consistency
    return config.get_cadence(phase)
