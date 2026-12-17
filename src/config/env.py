"""Environment Initialisation.

Location: src/config/env.py

Call :func:`initialize_environment` at the very top of every CLI entry
point  before any other local imports  so that environment variables
(SSL certs, OpenCV log level) are set before the libraries that read
them are imported.

Example::

    # cli/run_processing.py
    from src.config.env import initialize_environment
    initialize_environment()

    # all other imports follow here
    from src.pipeline.patrol import run_solar_patrol
    ...
"""
import logging
import os
import sys
import warnings

from src.core.logging import get_logger

logger = get_logger("src.config.env")

# Third-party loggers that are noisy at INFO/DEBUG level
_DEFAULT_QUIET_LOGGERS: tuple[str, ...] = (
    "matplotlib", "matplotlib.font_manager",
    "paramiko", "paramiko.transport",
    "urllib3", "urllib3.connectionpool",
    "sunpy", "astropy",
)


def initialize_environment(
        *,
        line_buffering:          bool            = True,
        ssl_certs:               bool            = True,
        opencv_quiet:            bool            = True,
        headless:                bool            = True,
        suppress_known_warnings: bool            = True,
        quiet_loggers:           tuple[str, ...] = _DEFAULT_QUIET_LOGGERS,
        scr_log_level:           int             = logging.INFO,
) -> None:
    """
    Set up the runtime environment for a Solar Patrol CLI entry point.

    Must be called **before** importing any library that reads environment
    variables at import time (OpenCV, certifi, matplotlib backend, etc.).

    Parameters
    ----------
    line_buffering : bool, optional
        Flush stdout/stderr on every newline.
    ssl_certs : bool, optional
        Point ``SSL_CERT_FILE`` to certifi's CA bundle.
    opencv_quiet : bool, optional
        ``OPENCV_LOG_LEVEL=ERROR``  must be set before ``import cv2``.
    headless : bool, optional
        Suppress all GUI/display attempts.  Sets ``MPLBACKEND=Agg`` and
        ``QT_QPA_PLATFORM=offscreen``.  Prevents the Qt platform-plugin
        crash when running on a headless cluster node.  Set to ``False``
        only in ``plot_fits.py`` which explicitly overrides to ``TkAgg``.
    suppress_known_warnings : bool, optional
        Silence named third-party warning categories (SunPy, Astropy WCS).
    quiet_loggers : tuple[str, ...], optional
        Loggers to set to ``WARNING`` level.
    scr_log_level : int, optional
        Level for the ``src`` root logger.
    """
    # --- SSL certificates ---
    if ssl_certs:
        try:
            import certifi
            os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        except ImportError:
            pass   # certifi not installed; system certs will be used

    # --- Astropy IERS ---
    try:
        from astropy.utils import iers
    except ImportError:
        pass
    else:
        iers.conf.auto_download = True
        iers.conf.auto_max_age = 30.0
        iers.conf.remote_timeout = 60.0  # optional

    # --- OpenCV (must happen before cv2 is imported) ---
    if opencv_quiet:
        os.environ["OPENCV_LOG_LEVEL"] = "ERROR"

    if headless:
        os.environ.setdefault("MPLBACKEND", "Agg")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    else:
        # Interactive mode  attempt TkAgg, fall back to Agg if unavailable
        # (e.g. headless cluster node reached despite headless=False)
        try:
            import tkinter  # noqa: F401   probe only, no actual use

            os.environ["MPLBACKEND"] = "TkAgg"
        except (ImportError, Exception):
            logger.warning("TkAgg unavailable (Tk not installed or no display); falling back to Agg.")
            os.environ["MPLBACKEND"] = "Agg"
        # Don't force offscreen Qt  let it find a real display
        os.environ.pop("QT_QPA_PLATFORM", None)

    # --- Line buffering ---
    if line_buffering:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(line_buffering=True)
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(line_buffering=True)

    # --- Third-party warning suppression ---
    if suppress_known_warnings:
        # Suppress specific noisy categories rather than using a blanket "ignore"
        _suppress_warning("sunpy.util.exceptions", "SunpyUserWarning")
        _suppress_warning("astropy.wcs.wcs",       "FITSFixedWarning")
        _suppress_warning("astropy.utils.exceptions", "AstropyWarning")
        _suppress_warning("astropy.io.fits.verify",   "VerifyWarning")

    # --- Logger levels ---
    for name in quiet_loggers:
        logging.getLogger(name).setLevel(logging.WARNING)

    # Configure the src root logger if not already set up
    scr_root = logging.getLogger("src")
    if not scr_root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
            datefmt="%H:%M:%S",
        ))
        scr_root.addHandler(handler)
    scr_root.setLevel(scr_log_level)

    logger.debug("Environment initialised.")


def _suppress_warning(module_path: str, class_name: str) -> None:
    """
    Suppress a warning category imported from *module_path*.

    Silently skipped when the module or class is not available so that
    ``initialize_environment`` never raises on minimal installs.
    """
    try:
        import importlib
        mod = importlib.import_module(module_path)
        category = getattr(mod, class_name)
        warnings.filterwarnings("ignore", category=category)
    except (ImportError, AttributeError):
        pass
