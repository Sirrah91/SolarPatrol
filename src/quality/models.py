"""Quality Models."""
from pathlib import Path
from typing import Self

from astropy.io import fits

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.core.types import RawImageArray
from src.io.models import FitsImage


# ---------------------------------------------------------------------------
# ImageQuality  lightweight scoring result, no pixel data
# ---------------------------------------------------------------------------

@dataclass_model
class ImageQuality(Serializable):
    """
    Quality metrics for a single fits_image  no pixel data attached.

    Safe to pass between threads or hold in large lists during group scoring.
    The ``score`` field drives all comparison operators so that
    ``max(scores)`` / ``min(scores)`` / ``sorted(scores)`` need no key
    function.

    Field renamed from ``quality`` → ``score`` to avoid the awkward double
    dereference ``selected.quality.quality`` now that :class:`SelectedImage`
    holds an :class:`ImageQuality` as its ``quality`` field.
    """
    index:    int
    path:     Path
    score:    float
    sharpness: float
    clouds:   float

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    @classmethod
    def compute(
            cls,
            index: int,
            path:  Path,
            sharpness: float,
            clouds:    float,
    ) -> Self:
        """
        Compute the composite score from components and construct.

        Replaces the two-step ``score = compute_quality_score(...); ImageQuality(...)``
        pattern in :func:`~src.quality.evaluation._score_image`::

            return ImageQuality.compute(index, path, sharpness, clouds)

        Formula: ``score = sharpness / (1 + clouds)``,  ``0.0`` when
        sharpness is non-positive.
        """
        from src.quality.scoring import compute_quality_score  # avoids circular import at module level
        score = compute_quality_score(sharpness=sharpness, clouds=clouds)
        return cls(index=index, path=path, score=score, sharpness=sharpness, clouds=clouds)

    # ------------------------------------------------------------------
    # Ordering  based on score
    # ------------------------------------------------------------------

    def __lt__(self, other: Self) -> bool:
        return self.score < other.score

    def __le__(self, other: Self) -> bool:
        return self.score <= other.score

    def __gt__(self, other: Self) -> bool:
        return self.score > other.score

    def __ge__(self, other: Self) -> bool:
        return self.score >= other.score

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    @property
    def filename(self) -> str:
        """Bare filename  ``Path(self.path).name``."""
        return self.path.name

    def is_cloudy(self, threshold: float) -> bool:
        """
        ``True`` if the cloud sub-score meets or exceeds *threshold*.

        Note: this tests the raw cloud component, not the composite score.
        Use :meth:`~src.clouds.models.CloudAnalysis.is_cloudy` for the
        full analysis decision during scoring.
        """
        return self.clouds >= threshold

    @property
    def quality_summary(self) -> str:
        """One-line log string::

            "sharpness=0.742  clouds=0.031  score=0.847"
        """
        return (
            f"sharpness={self.sharpness:.3f}  "
            f"clouds={self.clouds:.3f}  "
            f"score={self.score:.3f}"
        )


# ---------------------------------------------------------------------------
# SelectedImage  winner of group selection: data + metrics
# ---------------------------------------------------------------------------

@dataclass_model
class SelectedImage(Serializable):
    """
    Best fits_image from a group, bundled with pixel data and quality metrics.

    Composes :class:`~src.io.models.FitsImage` and :class:`ImageQuality`
    rather than repeating their fields.  The header is mutable
    (``frozen=False``) because it is legitimately updated downstream
    (WCS fill, BSCALE/BZERO update, etc.).

    Delegation properties provide flat access to the most-used fields so
    that existing call sites need not change immediately::

        selected.data      # FitsImage.data
        selected.header    # FitsImage.header
        selected.score     # ImageQuality.score
        selected.sharpness # ImageQuality.sharpness
    """
    fits_image:   FitsImage[RawImageArray]
    quality: ImageQuality

    # ------------------------------------------------------------------
    # FitsImage delegations
    # ------------------------------------------------------------------

    @property
    def data(self) -> RawImageArray:
        """Pixel array  shortcut for ``self.fits_image.data``."""
        return self.fits_image.data

    @property
    def header(self) -> fits.Header:
        """FITS header  shortcut for ``self.fits_image.header``."""
        return self.fits_image.header

    # ------------------------------------------------------------------
    # ImageQuality delegations
    # ------------------------------------------------------------------

    @property
    def score(self) -> float:
        """Composite quality score  shortcut for ``self.quality.score``."""
        return self.quality.score

    @property
    def sharpness(self) -> float:
        """Sharpness component  shortcut for ``self.quality.sharpness``."""
        return self.quality.sharpness

    @property
    def clouds(self) -> float:
        """Cloud sub-score  shortcut for ``self.quality.clouds``."""
        return self.quality.clouds

    @property
    def index(self) -> int:
        """Original group index  shortcut for ``self.quality.index``."""
        return self.quality.index

    @property
    def path(self) -> Path:
        """Source filepath  shortcut for ``self.quality.path``."""
        return self.quality.path

    @property
    def filename(self) -> str:
        """Bare filename  shortcut for ``self.quality.filename``."""
        return self.quality.filename

    @property
    def quality_summary(self) -> str:
        """One-line quality string  shortcut for ``self.quality.quality_summary``."""
        return self.quality.quality_summary
