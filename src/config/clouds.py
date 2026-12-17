"""Cloud Configuration."""
from argparse import Namespace
from typing import Self

from src.clouds.constants import (
    MAXDARK_DEFAULT,
    CLOUDS_THRESHOLD_DEFAULT,
)
from src.config.base import BaseConfig
from src.core.decorators import dataclass_model


@dataclass_model
class CloudConfig(BaseConfig):
    """Configuration for cloud metric extraction and scoring."""
    max_dark: float = MAXDARK_DEFAULT
    clouds_threshold: float = CLOUDS_THRESHOLD_DEFAULT
    use_cache: bool = False

    def __post_init__(self) -> None:
        pass

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        """Initialize cloud config from command-line arguments."""
        return cls(
            max_dark=float(getattr(args, "max_dark", MAXDARK_DEFAULT)),
            clouds_threshold=float(getattr(args, "clouds_threshold", CLOUDS_THRESHOLD_DEFAULT)),
            use_cache=bool(getattr(args, "use_cloud_cache", False)),
        )

    def collect_errors(self) -> list[str]:
        errors: list[str] = []

        if self.max_dark < 0:
            errors.append(f"maxdark must be non-negative, got {self.max_dark!r}")

        if self.clouds_threshold < 0:
            errors.append(f"clouds_threshold must be non-negative, got {self.clouds_threshold!r}")

        return errors

    def validate(self) -> None:
        """Ensure all numeric parameters are within valid ranges."""
        errors = self.collect_errors()

        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
