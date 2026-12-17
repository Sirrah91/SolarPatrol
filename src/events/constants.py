"""Event Detection Constants."""
from src.core.types import EventType

# Event Detection Defaults
#: Minimum GOES flare class. None means "accept all classes".
MIN_FLARE_CLASS_DEFAULT: str | None = None

#: Default event types to query from HEK
EVENT_TYPES_DEFAULT: tuple[EventType, ...] = ("FL",)
