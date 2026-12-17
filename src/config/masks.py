from argparse import Namespace
from typing import Self

from src.masks.constants import MAX_FACTOR_DEFAULT, OTSU_FACTOR_DEFAULT, PROMINENCE_THRESHOLD_DEFAULT
from src.config.base import BaseConfig
from src.core.decorators import dataclass_model


@dataclass_model
class MaskConfig(BaseConfig):
    """Parameters governing solar disk mask generation."""
    otsu_factor: float = OTSU_FACTOR_DEFAULT
    max_factor: float = MAX_FACTOR_DEFAULT
    prominence_threshold: float = PROMINENCE_THRESHOLD_DEFAULT

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        return cls(
            otsu_factor=float(getattr(args, "otsu_factor", OTSU_FACTOR_DEFAULT)),
            max_factor=float(getattr(args, "max_factor", MAX_FACTOR_DEFAULT)),
            prominence_threshold=float(getattr(args, "prominence_threshold", PROMINENCE_THRESHOLD_DEFAULT)),
        )

    def collect_errors(self) -> list[str]:
        errors: list[str] = []
        if self.otsu_factor <= 0:
            errors.append(f"otsu_factor must be positive, got {self.otsu_factor!r}")
        if self.max_factor <= 0:
            errors.append(f"max_factor must be positive, got {self.max_factor!r}")
        if self.prominence_threshold <= 0:
            errors.append(f"prominence_threshold must be positive, got {self.prominence_threshold!r}")
        return errors

    def validate(self) -> None:
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
