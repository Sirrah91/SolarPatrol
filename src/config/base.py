"""Base Configuration Class."""
import dataclasses
from typing import Any, Self

from src.core.models import Serializable
from src.config.exceptions import ConfigValidationError


class BaseConfig(Serializable):
    """
    Shared behaviour for all Solar Patrol configuration dataclasses.
    """

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate(self) -> None:
        """
        Validate field values.  Called by ``__post_init__`` in each subclass.

        Override this in subclasses to raise ``ValueError`` for invalid
        combinations.  The default implementation is a no-op.

        Raises
        ------
        ValueError
            If any field value or combination is invalid.
        """

    @staticmethod
    def raise_if_invalid(errors: list[str]) -> None:
        if errors:
            raise ConfigValidationError(errors)

    def _collect_nested_errors(self, errors: list[str]) -> None:
        """
        Validate all nested BaseConfig fields and append their errors,
        prefixed with the field name.  Call this at the end of any validate()
        that contains nested configs.
        """
        for f in self._fields(self):
            val = getattr(self, f.name)
            if isinstance(val, BaseConfig):
                try:
                    val.validate()
                except ConfigValidationError as exc:
                    errors.extend(f"{f.name}.{e}" for e in exc.errors)

    # ------------------------------------------------------------------
    # Mutation (immutable-style)
    # ------------------------------------------------------------------

    def replace(self, **changes: Any) -> Self:
        """
        Return a **new** instance of this config with some fields replaced.

        Equivalent to ``dataclasses.replace(self, **changes)`` but callable
        as a method.

        Parameters
        ----------
        **changes
            Field name → new value pairs.

        Returns
        -------
        BaseConfig
            A new instance of the same type.

        Examples
        --------
        >>> fast_cfg = cfg.replace(fast_processing=True)
        """
        return dataclasses.replace(self, **changes)  # type: ignore[arg-type]
