from glob import glob
from pathlib import Path

from src.core.logging import get_logger

logger = get_logger("cli.utils")


def wait_for_exit(message: str = "Press Enter to exit.") -> None:
    print(message, flush=True)
    input()


def expand_globs(patterns: list[str]) -> list[Path]:
    """
    Expand shell-style glob patterns into a unique list of paths.

    Literal paths are preserved. If a glob pattern matches no files, a
    warning is logged and the pattern itself is kept as a Path so that
    downstream code can report a missing file if appropriate.
    """
    files: list[Path] = []

    for pattern in patterns:
        matches = sorted(glob(pattern))
        if matches:
            files.extend(map(Path, matches))
        else:
            if any(c in pattern for c in "*?[]"):
                logger.warning(f"Pattern matched no files: %s", pattern)
            files.append(Path(pattern))

    # Remove duplicates while preserving order.
    return list(dict.fromkeys(files))
