from pathlib import Path

from src.core.logging import get_logger
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path

logger = get_logger("io.discovery.fits")


def find_fits_files(
        directory: Path | str,
        pattern: str = "*.fits",
        *,
        recursive: bool = False,
        sort: bool = True,
) -> list[Path]:
    """
    Discover FITS files in a directory.

    Returns resolved Path objects.
    """
    root = parse_path(directory)

    if not root.exists():
        raise FileNotFoundError(f"Input directory not found: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Input path is not a directory: {root}")

    matches = root.rglob(pattern) if recursive else root.glob(pattern)
    files = [p.absolute() for p in matches if is_file(p)]

    if sort:
        files.sort()

    logger.debug(
        f"Found {len(files)} file(s) matching '{pattern}' in {root}"
        + (" (recursive)" if recursive else "")
    )
    return files
