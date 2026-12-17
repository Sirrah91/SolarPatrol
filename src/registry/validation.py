"""Registry validation.

Eagerly constructs and validates every entry across all registries.
Intended for CI or a startup health-check  normal runs only need the
single instrument/observatory their config selects, and this module
exists precisely so that requirement doesn't leak into per-run behavior.
"""
from src.core.logging import get_logger
from src.registry.wavelengths import _BUILDERS as _WAVELENGTH_BUILDERS
from src.registry.wavelengths import get_wavelength
from src.registry.instruments import _BUILDERS as _INSTRUMENT_BUILDERS
from src.registry.instruments import get_instrument
from src.registry.observatories import _BUILDERS as _OBSERVATORY_BUILDERS
from src.registry.observatories import get_observatory

logger = get_logger("registry.validation")


def validate_all_wavelengths() -> list[Exception]:
    """Construct every registered wavelength. Returns a list of failures."""
    errors: list[Exception] = []
    for key in sorted(_WAVELENGTH_BUILDERS):
        try:
            get_wavelength(key)
            logger.debug(f"Wavelength '{key}' validated OK.")
        except Exception as exc:
            logger.error(f"Wavelength '{key}' failed validation: {exc}")
            errors.append(exc)
    return errors


def validate_all_instruments() -> list[Exception]:
    """Construct every registered instrument. Returns a list of failures."""
    errors: list[Exception] = []
    for key in sorted(_INSTRUMENT_BUILDERS):
        try:
            get_instrument(key)
            logger.debug(f"Instrument '{key}' validated OK.")
        except Exception as exc:
            logger.error(f"Instrument '{key}' failed validation: {exc}")
            errors.append(exc)
    return errors


def validate_all_observatories() -> list[Exception]:
    """Construct every registered observatory. Returns a list of failures."""
    errors: list[Exception] = []
    for key in sorted(_OBSERVATORY_BUILDERS):
        try:
            get_observatory(key)
            logger.debug(f"Observatory '{key}' validated OK.")
        except Exception as exc:
            logger.error(f"Observatory '{key}' failed validation: {exc}")
            errors.append(exc)
    return errors


def validate_all_registries() -> None:
    """
    Validate every instrument and every observatory across all registries.

    Raises
    ------
    ExceptionGroup
        If one or more entries across any registry fail to construct,
        containing every underlying exception so all misconfigurations
        are visible at once rather than stopping at the first failure.
    """
    errors = validate_all_wavelengths() + validate_all_instruments() + validate_all_observatories()
    if errors:
        raise ExceptionGroup(
            f"{len(errors)} registry entr{'y' if len(errors) == 1 else 'ies'} failed validation.",
            errors,
        )
    n_wavelengths = len(_WAVELENGTH_BUILDERS)
    n_instruments = len(_INSTRUMENT_BUILDERS)
    n_observatories = len(_OBSERVATORY_BUILDERS)
    logger.info(
        f"All registries validated OK "
        f"({n_wavelengths} wavelength(s), {n_instruments} instrument(s), {n_observatories} observatory/ies)."
    )
