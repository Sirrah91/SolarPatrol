"""Pipeline Exceptions."""


class StopProcessingError(Exception):
    """
    Raised by ``process_single_group`` when the user requests an early stop.

    Caught by the outer loop in ``run_solar_patrol`` to ``break`` cleanly
    rather than ``continue`` to the next group.

    Distinct from returning ``None`` (which means "no valid fits_image in this
    group, skip and continue").
    """


class ManualTimeSelectionError(Exception):
    """User requested manual selection of the next processing time."""
