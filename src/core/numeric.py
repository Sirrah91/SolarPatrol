def nan_if_none(value: float | None) -> float:
    """Convert ``None`` to ``nan``  for functions that use NaN as 'no value'."""
    return float("nan") if value is None else value
