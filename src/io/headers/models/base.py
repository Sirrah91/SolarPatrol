"""
Shared base for header metadata models (SolarWCS, SolarNet, Provenance, ...).

A mixin, so a model is declared as

    @dataclass_model
    class SolarNet(HeaderWriter, Serializable): ...

Overlap between models is allowed on purpose: each model writes every keyword
it needs to stand on its own, and ``_put`` makes that safe. By default the
FIRST writer of a keyword wins and later writers leave it alone, so applying
SolarWCS, Provenance and SolarNet in any combination or order gives one
consistent header (for equal values the order does not matter at all).

overwrite resolution, per call:   _put(..., overwrite=True/False)
                          else:   the model's ``overwrite`` field/attribute
                          else:   False (class default)

Keys that describe *this file as produced now* (DATE, FILENAME, OBS_HDU,
SOLARNET, PROC_SW, ...) are written with ``overwrite=True`` by the models, so a
stale raw-header value can never win. A skipped write whose value differs from
the existing one is logged at DEBUG.

It has no dataclass fields, so it does not touch ``Serializable``. If
``dataclass_model`` uses ``slots=True``, add ``__slots__ = ()`` below.
"""
from astropy.io import fits
from src.core.logging import get_logger

logger = get_logger("io.headers.models.base")


class HeaderWriter:
    overwrite = False

    @staticmethod
    def _first(header: fits.Header | None, *keys: str):
        """First of ``keys`` present in ``header`` with a non-empty value, else None."""
        if header is None:
            return None
        for key in keys:
            value = header.get(key)
            if value not in (None, ""):
                return value
        return None

    def _put(self, header: fits.Header, key: str, value, comment: str = "",
             *, overwrite: bool | None = None) -> None:
        """Set a card. None is skipped (never write a guess)."""
        if value is None:
            return
        effective = self.overwrite if overwrite is None else overwrite
        if key in header and not effective:
            if header[key] != value:
                logger.debug("%s: kept existing %r, skipped %r", key, header[key], value)
            return
        header.set(key, value, comment)

    def apply(self, header: fits.Header) -> fits.Header:
        raise NotImplementedError
