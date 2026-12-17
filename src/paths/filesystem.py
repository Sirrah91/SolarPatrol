import os
import shutil
from pathlib import Path

from src.core.logging import get_logger
from src.paths.parsing import parse_path

logger = get_logger("paths.filesystem")


def mkdir(
        dir_or_file_path: Path | str,
        *,
        is_file_path: bool = False,
) -> None:
    """
    Ensure that a directory exists.

    If `is_file_path` is True, create the parent directory of the given file path.
    If `is_file_path` is False, treat the input as a directory path.

    No permissions are changed here.
    """
    path = parse_path(dir_or_file_path)
    directory = path.parent if is_file_path else path

    if directory.exists() and not directory.is_dir():
        raise NotADirectoryError(f"Path exists but is not a directory: {directory}")

    created = not directory.exists()
    directory.mkdir(parents=True, exist_ok=True)
    if created:
        logger.debug(f"Created directory: {directory}")


def is_file(path: Path) -> bool:
    """Wrapper to cover for cases of no permissions"""
    try:
        return path.is_file()
    except OSError:
        return False


def remove_if_exists(filename: Path | str | None) -> None:
    """
    Remove a file if it exists.
    """
    if filename is None:
        return

    file_path = parse_path(filename)

    try:
        if is_file(file_path) or file_path.is_symlink():
            file_path.unlink(missing_ok=True)
    except Exception as e:
        logger.info(f"Failed to delete file {file_path.name}: \n\t{e}")


def apply_permissions(
        path: Path | str,
        group: str = "patrola",
        *,
        mode: int = 0o664,
) -> None:
    """
    Set permissions and, if possible, group ownership.
    """
    path_obj = parse_path(path)

    try:
        os.chmod(path_obj, mode)
    except Exception as exc:
        logger.debug(f"chmod failed for {path_obj}: {exc}")

    try:
        shutil.chown(path_obj, group=group)
    except (AttributeError, NotImplementedError, LookupError, PermissionError, OSError) as exc:
        logger.debug(f"chown skipped for {path_obj}: {exc}")


def ensure_readable_directory(path: Path | str) -> Path:
    """Validate that a directory exists and is readable, or raise."""
    directory = parse_path(path)

    if not directory.exists():
        raise FileNotFoundError(f"Directory not found: {directory}")
    if not directory.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {directory}")
    if not os.access(directory, os.R_OK | os.X_OK):
        raise PermissionError(f"Directory is not readable: {directory}")

    return directory


def is_writable_directory(path: Path | str) -> bool:
    """
    Check whether a path exists, is a directory, and is writable.
    """
    try:
        p = parse_path(path)

        if not p.exists():
            return False
        if not p.is_dir():
            return False

        return os.access(p, os.W_OK | os.X_OK)

    except Exception:
        return False
