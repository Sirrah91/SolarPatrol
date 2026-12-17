"""I/O Sub-Configurations for Solar Patrol."""
from argparse import Namespace
from pathlib import Path
from typing import Self

from src.config.base import BaseConfig
from src.core.decorators import dataclass_model
from src.core.typing import as_literal
from src.core.logging import get_logger
from src.core.types import FitsSaveMode, FitsTargetType
from src.paths.parsing import parse_path

logger = get_logger("config.io")


@dataclass_model
class InputConfig(BaseConfig):
    """Configuration governing pipeline inputs."""
    data_dir: Path

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        return cls(
            data_dir=parse_path(getattr(args, "data_dir"))
        )

    def collect_errors(self) -> list[str]:
        errors: list[str] = []
        if not isinstance(self.data_dir, Path):
            errors.append("data_dir must be a Path")

        return errors

    def validate(self) -> None:
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)


@dataclass_model
class OutputConfig(BaseConfig):
    """Configuration governing pipeline output destination pathways."""
    output_dir: Path

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        return cls(
            output_dir=parse_path(getattr(args, "output_dir")),
        )

    def collect_errors(self) -> list[str]:
        errors: list[str] = []
        if not isinstance(self.output_dir, Path):
            errors.append("output_dir must be a Path")

        return errors

    def validate(self) -> None:
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)


@dataclass_model
class FitsFormatConfig(BaseConfig):
    """Configuration governing the structural serialization rules for FITS files."""
    save_mode: FitsSaveMode = "standard"
    compressed: bool = False
    use_full_dynamic_range: bool = False
    overwrite: bool = False
    target_type: FitsTargetType = "int16"

    def __post_init__(self) -> None:
        # No compression for PrimaryHDU
        if self.save_mode == "flat":
            if self.compressed:
                logger.warning(
                    "Flat FITS does not support compression. Forcing "
                    "compressed=False."
                )
                object.__setattr__(self, "compressed", False)

        # Business rule: If uncompressed, force full dynamic range
        if not self.compressed:
            if not self.use_full_dynamic_range:
                logger.warning(
                    "Uncompressed mode selected. Forcing "
                    "use_full_dynamic_range=True to maximize precision."
                )
            object.__setattr__(self, "use_full_dynamic_range", True)

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        return cls(
            save_mode=as_literal(getattr(args, "save_mode", "standard"), FitsSaveMode),
            compressed=getattr(args, "compressed", None),
            use_full_dynamic_range=bool(getattr(args, "use_full_dynamic_range", False)),
            overwrite=bool(getattr(args, "overwrite_processed_fits", False)),
            target_type=getattr(args, "target_type", "int16"),
        )

    def collect_errors(self) -> list[str]:
        errors: list[str] = []
        return errors

    def validate(self) -> None:
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
