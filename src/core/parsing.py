def strnone_to_none(value: str | None) -> str | None:
    """Convert the string ``"None"`` / ``"null"`` / ``""`` to ``None``."""
    if value is None:
        return None
    return None if value.strip().lower() in ("none", "null", "") else value


def parse_optional_int(value: str | int | None) -> int | None:
    return None if value is None else int(value)


def parse_optional_float(value: str | float | None) -> float | None:
    return None if value is None else float(value)
