"""Figure Configuration."""
import dataclasses
from argparse import Namespace
from typing import Self

from src.config.base import BaseConfig
from src.core.decorators import dataclass_model
from src.core.types import FigureFormat
from src.core.typing import as_literal, as_typed_tuple, as_optional_float
from src.visual.constants import (
    FIGURE_FORMAT_DEFAULT,
    FIGURE_SIZE_DEFAULT,
    JPEG_OPTIMIZE_DEFAULT,
    JPEG_PROGRESSIVE_DEFAULT,
    JPEG_QUALITY_DEFAULT,
    JPEG_SUBSAMPLING_DEFAULT,
    MAX_PREVIEW_DIM_DEFAULT,
)


@dataclass_model
class FigureConfig(BaseConfig):
    """
    Configuration for preview figure rendering and JPEG encoding.

    ``dpi`` is derived in ``__post_init__`` from ``figsize`` and
    ``max_preview_dim`` rather than accepted as a free parameter, so the
    rendered raster size can never drift out of sync with the data's
    downsample target.
    """
    figsize: tuple[int, int] = FIGURE_SIZE_DEFAULT
    max_preview_dim: int = MAX_PREVIEW_DIM_DEFAULT
    figure_format: FigureFormat = FIGURE_FORMAT_DEFAULT
    jpeg_quality: int = JPEG_QUALITY_DEFAULT
    jpeg_subsampling: int = JPEG_SUBSAMPLING_DEFAULT
    jpeg_optimize: bool = JPEG_OPTIMIZE_DEFAULT
    jpeg_progressive: bool = JPEG_PROGRESSIVE_DEFAULT
    rotate_image: bool = False
    add_guide_lines: bool = False
    saturation_level: float | None = None
    dpi: int = dataclasses.field(init=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "dpi", round(self.max_preview_dim / self.figsize[0]))

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        """Build a ``FigureConfig`` directly from CLI arguments."""
        return cls(
            figsize=as_typed_tuple(getattr(args, "preview_figsize", FIGURE_SIZE_DEFAULT), int, n=2),
            max_preview_dim=int(getattr(args, "preview_max_dim", MAX_PREVIEW_DIM_DEFAULT)),
            figure_format=as_literal(getattr(args, "preview_format", FIGURE_FORMAT_DEFAULT), FigureFormat),
            jpeg_quality=int(getattr(args, "preview_jpeg_quality", JPEG_QUALITY_DEFAULT)),
            jpeg_subsampling=int(getattr(args, "preview_jpeg_subsampling", JPEG_SUBSAMPLING_DEFAULT)),
            jpeg_optimize=bool(getattr(args, "preview_jpeg_optimize", False)),
            jpeg_progressive=bool(getattr(args, "preview_jpeg_progressive", False)),
            rotate_image=bool(getattr(args, "preview_rotate_image", False)),
            add_guide_lines=bool(getattr(args, "preview_add_guide_lines", False)),
            saturation_level=as_optional_float(getattr(args, "preview_saturation_level", None)),
        )

    @classmethod
    def LD(cls) -> Self:
        """Low-definition preview: fast to render/encode."""
        return cls(
            figsize=(8, 8),
            max_preview_dim=1024,
            jpeg_quality=85,
            jpeg_subsampling=2,  # 4:2:0
        )

    @classmethod
    def HD(cls) -> Self:
        """High-definition preview: full quality, slower."""
        return cls(
            figsize=(8, 8),
            max_preview_dim=2048,
            jpeg_quality=95,
            jpeg_subsampling=0,  # 4:4:4
        )

    @property
    def savefig_kwargs(self) -> dict:
        """Kwargs for ``fig.savefig``, derived from this config."""
        return {
            "dpi": self.dpi,
            "pil_kwargs": {
                "quality": self.jpeg_quality,
                "subsampling": self.jpeg_subsampling,
                "optimize": self.jpeg_optimize,
                "progressive": self.jpeg_progressive,
            },
        }

    def collect_errors(self) -> list[str]:
        errors: list[str] = []

        if len(self.figsize) != 2 or any(v <= 0 for v in self.figsize):
            errors.append(f"figsize must be a 2-tuple of positive numbers, got {self.figsize!r}")

        if self.max_preview_dim <= 0:
            errors.append(f"max_preview_dim must be positive, got {self.max_preview_dim!r}")

        if self.figure_format not in ("jpg", "jpeg", "png"):
            errors.append(f"figure_format must be 'jpg', 'jpeg', or 'png', got {self.figure_format!r}")

        if not (1 <= self.jpeg_quality <= 100):
            errors.append(f"jpeg_quality must be in [1, 100], got {self.jpeg_quality!r}")

        if self.jpeg_subsampling not in (0, 1, 2):
            errors.append(f"jpeg_subsampling must be 0, 1, or 2, got {self.jpeg_subsampling!r}")

        if self.saturation_level is not None and self.saturation_level <= 0:
            errors.append(f"saturation_level must be positive, got {self.saturation_level!r}")

        return errors

    def validate(self) -> None:
        """Ensure figure and JPEG-encoding parameters are self-consistent."""
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
