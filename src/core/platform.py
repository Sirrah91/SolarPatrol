import platform
import sys

from src.core.logging import get_logger

logger = get_logger("core.platform")


def return_platform() -> str:
    """
    Return a short string identifying the current operating system.

    Returns ``"linux"``, ``"mac"``, ``"windows"``, or ``"unknown"``.
    """
    system = platform.system().lower()
    if "linux" in system:
        return "linux"
    if "darwin" in system:
        return "mac"
    if "windows" in system or "win32" in sys.platform:
        return "windows"
    return "unknown"


def is_cluster_machine() -> bool:
    return platform.node().lower() in {"radegast", "photosphere", "chromosphere", "huitzilopochtli", "ra"}
