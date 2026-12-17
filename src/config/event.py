"""
Event Configuration.
"""
from argparse import Namespace
from pathlib import Path
from typing import Self

from src.config.base import BaseConfig
from src.core.decorators import dataclass_model
from src.core.types import EventType
from src.events.constants import EVENT_TYPES_DEFAULT, MIN_FLARE_CLASS_DEFAULT
from src.paths.filesystem import is_file
from src.paths.parsing import parse_path


@dataclass_model
class EventConfig(BaseConfig):
    """Configuration of event information sources."""
    hek_table_file: Path | None = None
    event_types: tuple[EventType, ...] = EVENT_TYPES_DEFAULT
    min_flare_class: str | None = MIN_FLARE_CLASS_DEFAULT

    def __post_init__(self) -> None:
        pass

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        """Extract event filtering rules from CLI arguments."""
        return cls(
            hek_table_file=parse_path(getattr(args, "hek_table_file", None)),
            event_types=getattr(args, "event_types", EVENT_TYPES_DEFAULT),
            min_flare_class=getattr(args, "min_flare_class", MIN_FLARE_CLASS_DEFAULT),
        )

    @property
    def uses_local_table(self) -> bool:
        """Check if a local HEK table file is configured."""
        return self.hek_table_file is not None

    @property
    def includes_flares(self) -> bool:
        """``True`` if flare events (``"FL"``) are in the active event types."""
        return "FL" in self.event_types

    def collect_errors(self) -> list[str]:
        errors: list[str] = []

        label, file_path = "hek_table_file", self.hek_table_file

        if file_path is not None:
            if not isinstance(file_path, Path):
                errors.append(f"{label} must be a Path or None, got {type(file_path)!r}")
                if not is_file(file_path):
                    errors.append(f"{label} not found: {file_path!r}")

        if not self.event_types:
            errors.append("event_types must not be empty")

        # Validate flare-class format (e.g. "C1.0", "M5.0", "X1.0")
        if self.min_flare_class:
            cls_str = self.min_flare_class.strip().upper()
            if cls_str and cls_str[0] not in ("A", "B", "C", "M", "X", "-"):
                errors.append(
                    f"EventConfig: min_flare_class looks invalid: {self.min_flare_class!r}. "
                    "Expected a GOES class like 'C1.0', 'M5.0', 'X1.0', or '-'."
                )

        return errors

    def validate(self) -> None:
        """Ensure at least one event type is selected."""
        errors = self.collect_errors()

        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
