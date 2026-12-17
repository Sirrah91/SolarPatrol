from functools import wraps
from dataclasses import dataclass

import logging
from typing import Callable, Any, ParamSpec, TypeVar, dataclass_transform

from src.core.logging import get_logger
from src.pipeline.exceptions import StopProcessingError, ManualTimeSelectionError

P = ParamSpec("P")
R = TypeVar("R")
T = TypeVar("T")

# Fallback logger if none is explicitly provided
_fallback_logger = get_logger("core.decorators")


def safe_call(
        func: Callable[P, R] | None = None,
        *,
        default: Any = None,
        logger: logging.Logger | None = None,
) -> Callable[[Callable[P, R]], Callable[P, Any]] | Callable[P, Any]:
    """
    Decorator that catches exceptions, logs them to a specified logger, and returns a default value.

    Examples
    -----
    @safe_call
    def helper(...):
        ...

    @safe_call(default="-", logger=logger)
    def make_text(...):
        ...
    """
    # Resolve which logger to target
    target_logger = logger if logger is not None else _fallback_logger

    def _decorator(f: Callable[P, R]) -> Callable[P, Any]:
        @wraps(f)
        def wrap(*args: P.args, **kwargs: P.kwargs) -> Any:
            try:
                return f(*args, **kwargs)
            except (StopProcessingError, ManualTimeSelectionError):
                raise
            except Exception:
                target_logger.exception(f"Unhandled exception in {f.__qualname__}")
                return default

        return wrap

    # Handle both @safe_call and @safe_call(...) usage
    return _decorator(func) if callable(func) else _decorator


@dataclass_transform(
    kw_only_default=True,
    frozen_default=True,
    field_specifiers=(),
)
def dataclass_model(
        cls: type[T] | None = None,
        *,
        slots: bool = True,
        frozen: bool = True,
        kw_only: bool = True,
        repr: bool = False,
) -> Callable[[type[T]], type[T]] | type[T]:
    """
    Dataclass decorator for project data models.

    Examples
    -----
    @dataclass_model
    class Model:
        ...

    @dataclass_model(frozen=False)
    class Model:
        ...
    """

    def _decorator(cls: type[T]) -> type[T]:
        return dataclass(
            slots=slots,
            frozen=frozen,
            kw_only=kw_only,
            repr=repr,
        )(cls)

    return _decorator(cls) if cls is not None else _decorator
