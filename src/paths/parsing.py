from pathlib import Path


def parse_path(path_object: Path | str | None) -> Path | None:
    """
    Normalise a path value to :class:`~pathlib.Path` or ``None``.

    Mirrors :func:`~src.time.parsing.parse_datetime`  accepts whatever
    the caller has (string, Path, or None) and returns a canonical type.

    Parameters
    ----------
    path_object : str, Path, or None
        Input path.

    Returns
    -------
    Path or None
        ``None`` if *path* is ``None`` or an empty string.

    Examples
    --------
    >>> parse_path("/data/fits")
    PosixPath('/data/fits')
    >>> parse_path(Path("/data/fits"))
    PosixPath('/data/fits')
    >>> parse_path(None) is None
    True
    >>> parse_path("") is None
    True
    """
    if path_object is None:
        return None
    if isinstance(path_object, Path):
        return path_object.expanduser()
    stripped = str(path_object).strip()
    return Path(stripped).expanduser() if stripped else None
