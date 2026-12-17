"""GOES X-ray flare classification <-> flux conversion."""
import re

from src.events.utils import clean_text

# erg / cm^2 / s coefficient per classification letter
_GOES_COEFFICIENT = {"A": 1e-5, "B": 1e-4, "C": 1e-3, "M": 1e-2, "X": 1e-1}


def classification_to_flux(flare_class: str) -> str | None:
    """Convert e.g. 'C3.0' -> '3.0E-03', or None if unparseable."""
    m = re.match(r"^([A-Za-z])(\d+\.?\d*)$", flare_class.strip())
    if not m:
        return None
    letter, number = m.group(1).upper(), m.group(2)
    coeff = _GOES_COEFFICIENT.get(letter)
    if coeff is None:
        return None
    try:
        flux = float(number) * coeff
    except ValueError:
        return None
    return f"{flux:.1E}"


def flux_to_classification(flux_str: str) -> str | None:
    """Convert e.g. '6.6E-04' -> 'X6.6' by GOES coefficient bucket."""
    try:
        flux = float(flux_str)
    except (TypeError, ValueError):
        return None
    if flux <= 0:
        return None
    for letter, coeff in sorted(_GOES_COEFFICIENT.items(), key=lambda kv: -kv[1]):
        if flux >= coeff:
            return f"{letter}{flux / coeff:.1f}"
    return None


def format_particulars(flare_class: str | None) -> str:
    """Build the two-component 'Particulars' field: classification + derived flux."""
    cls = clean_text(flare_class)
    if cls is None:
        return f"{'-':<7}-"
    flux_str = classification_to_flux(cls) or "-"
    return f"{cls:<7}{flux_str}"


def extract_classification(particulars_text: str) -> str | None:
    """Pull classification from a raw 'Particulars' field, deriving from flux if needed."""
    cls_match = re.search(r"([A-Za-z]\d+\.?\d*)", particulars_text)
    flux_match = re.search(r"(\d+\.?\d*[Ee][+-]?\d+)", particulars_text)

    cls_clean = clean_text(cls_match.group(1) if cls_match else None)
    flux_clean = clean_text(flux_match.group(1) if flux_match else None)

    if cls_clean is None and flux_clean is not None:
        cls_clean = flux_to_classification(flux_clean)

    return clean_text(cls_clean, default="-")
