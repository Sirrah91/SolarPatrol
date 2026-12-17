"""
Calibration Configuration.
"""
from argparse import Namespace
from pathlib import Path
from typing import Self

from src.config.base import BaseConfig
from src.core.constants import BACKGROUND_VALUE_DEFAULT, FILL_VALUE_DEFAULT
from src.core.decorators import dataclass_model
from src.core.numeric import nan_if_none
from src.core.parsing import parse_optional_float
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path


@dataclass_model
class CalibrationConfig(BaseConfig):
    """Calibration and fits_image-orientation settings."""
    dark_frame_file: Path | None = None
    flat_field_file: Path | None = None
    apply_derotation: bool = False
    apply_ld_correction: bool = False
    fill_value: float = FILL_VALUE_DEFAULT
    background_value: float | None = BACKGROUND_VALUE_DEFAULT

    def __post_init__(self) -> None:
        pass

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        """Construct config instance from CLI arguments."""
        return cls(
            dark_frame_file=parse_path(getattr(args, "dark_frame_file", None)),
            flat_field_file=parse_path(getattr(args, "flat_field_file", None)),
            apply_derotation=bool(getattr(args, "apply_derotation", False)),
            apply_ld_correction=bool(getattr(args, "apply_ld_correction", False)),
            fill_value=nan_if_none(getattr(args, "fill_value", FILL_VALUE_DEFAULT)),
            background_value=parse_optional_float(getattr(args, "background_value", BACKGROUND_VALUE_DEFAULT)),
        )

    @property
    def enabled(self) -> bool:
        """Check if any calibration or rotation is active."""
        return any(
            (
                self.dark_frame_file is not None,
                self.flat_field_file is not None,
                self.apply_derotation,
                self.apply_ld_correction,
                self.background_value is not None,
            )
        )

    @property
    def needs_dark_frame(self) -> bool:
        """Determine if a dark frame file is required."""
        return self.dark_frame_file is not None

    @property
    def needs_flat_field(self) -> bool:
        """Determine if a flat field file is required."""
        return self.flat_field_file is not None

    @property
    def apply_background_replacement(self) -> bool:
        """``True`` when off-disk pixels should be replaced."""
        return self.background_value is not None

    def collect_errors(self) -> list[str]:
        errors: list[str] = []

        for label, file_path in (
                ("dark_frame_file", self.dark_frame_file),
                ("flat_field_file", self.flat_field_file),
        ):
            if file_path is None:
                continue

            if not isinstance(file_path, Path):
                errors.append(f"{label} must be a Path or None, got {type(file_path)!r}")
                continue

            if not is_file(file_path):
                errors.append(f"{label} not found: {file_path!r}")

        return errors

    def validate(self) -> None:
        """Ensure file path types are correct strings or None."""
        errors = self.collect_errors()

        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
