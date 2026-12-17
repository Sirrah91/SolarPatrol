"""Representative Image Selection Configuration."""
from argparse import Namespace
from datetime import datetime
from dataclasses import field
from typing import Self

from src.clouds.constants import CLOUDS_THRESHOLD_DEFAULT
from src.config.base import BaseConfig
from src.config.io import InputConfig, OutputConfig
from src.core.constants import PARTS_DEFAULT, MAX_WORKERS_DEFAULT, USE_FAST_ALGORITHMS_DEFAULT, MAX_WORKERS_LIMIT
from src.core.decorators import dataclass_model
from src.core.logging import get_logger
from src.grouping.buckets import BucketStrategy
from src.time.parsing import parse_datetime

logger = get_logger("config.representative_images")


def _parse_bucket_strategy(value: str | BucketStrategy | None) -> BucketStrategy:
    """Parse a CLI string (or pass through an existing enum) into a BucketStrategy."""
    if value is None:
        return BucketStrategy.TIME
    if isinstance(value, BucketStrategy):
        return value
    try:
        return BucketStrategy(str(value).lower())
    except ValueError:
        valid = ", ".join(s.value for s in BucketStrategy)
        raise ValueError(f"Invalid bucket strategy {value!r}. Must be one of: {valid}")


@dataclass_model
class RepresentativeImagesConfig(BaseConfig):
    """Settings for selecting and exporting representative images across a time window."""
    input: InputConfig = field(default_factory=InputConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    parts: int = PARTS_DEFAULT
    bucket_strategy: BucketStrategy = BucketStrategy.TIME
    use_fast_algorithms: bool = USE_FAST_ALGORITHMS_DEFAULT
    max_workers: int = MAX_WORKERS_DEFAULT
    clouds_threshold: float = CLOUDS_THRESHOLD_DEFAULT
    from_time: datetime | None = None
    to_time: datetime | None = None

    def __post_init__(self) -> None:
        self.validate()

        if self.max_workers > MAX_WORKERS_LIMIT:
            logger.warning(
                "max_workers=%d exceeds limit (%d); clamping to %d.",
                self.max_workers,
                MAX_WORKERS_LIMIT,
                MAX_WORKERS_LIMIT
            )
            object.__setattr__(self, "max_workers", MAX_WORKERS_LIMIT)

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        """Construct config instance from CLI arguments."""
        return cls(
            input=InputConfig.from_args(args),
            output=OutputConfig.from_args(args),
            parts=int(getattr(args, "parts", PARTS_DEFAULT)),
            bucket_strategy=_parse_bucket_strategy(getattr(args, "bucket_strategy", None)),
            use_fast_algorithms=bool(getattr(args, "use_fast_algorithms", USE_FAST_ALGORITHMS_DEFAULT)),
            max_workers=int(getattr(args, "max_workers", MAX_WORKERS_DEFAULT)),
            clouds_threshold=float(getattr(args, "clouds_threshold", CLOUDS_THRESHOLD_DEFAULT)),
            from_time=parse_datetime(getattr(args, "from_time", None)),
            to_time=parse_datetime(getattr(args, "to_time", None)),
        )

    @property
    def has_time_window(self) -> bool:
        """``True`` when either time bound was explicitly set."""
        return self.from_time is not None or self.to_time is not None

    def collect_errors(self) -> list[str]:
        errors: list[str] = []

        if self.parts <= 0:
            errors.append(f"parts must be positive, got {self.parts!r}")

        if self.max_workers <= 0:
            errors.append(f"max_workers must be positive, got {self.max_workers!r}")

        if not isinstance(self.bucket_strategy, BucketStrategy):
            errors.append(f"bucket_strategy must be a BucketStrategy, got {type(self.bucket_strategy)!r}")

        if self.from_time and self.to_time and self.from_time > self.to_time:
            errors.append(f"from_time > to_time")

        return errors

    def validate(self) -> None:
        """Ensure required paths exist and settings are internally consistent."""
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
