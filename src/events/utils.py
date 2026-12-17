"""Shared Event Utilities."""


def clean_text(value: object, *, default: str | None = None) -> str | None:
    """
    Normalise a string-like value; convert placeholders to *default*.

    Placeholders that become ``None`` (or *default*): ``""``, ``"-"``,
    ``"None"``, ``"nan"``.

    Parameters
    ----------
    value : object
        Raw value from a HEK row, log file, or report field.
    default : str or None, optional
        Returned when *value* is absent or a placeholder.  ``None``.
    """
    if value is None:
        return default
    text = str(value).strip()
    if text in {"", "-", "None", "nan"}:
        return default
    return text


def normalize_region(value) -> str | None:
    """Strip placeholder/zero-padding from a region number field."""
    text = clean_text(value)
    if text is None:
        return None
    return str(int(text)) if text.isdigit() else text
