import dataclasses
import json
from typing import Any, Iterator, NamedTuple

from src.core.json import json_serial


class _PlainField(NamedTuple):
    """Field-like descriptor for non-dataclass objects, mirroring the
    subset of ``dataclasses.Field`` that :class:`Serializable` relies on
    (just ``.name``)."""
    name: str


class Serializable:
    """
    Mixin providing serialisation and human-readable representations.

    Works with dataclass-based models (using their declared fields, in
    declaration order) and with plain classes (using instance attributes,
    in assignment order).
    """

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def keys(self) -> tuple[str, ...]:
        return tuple(
            field.name
            for field in self._fields(self)
        )

    def values(self) -> tuple[Any, ...]:
        """Return field values in declaration order."""
        return tuple(
            getattr(self, field.name)
            for field in self._fields(self)
        )

    def items(self) -> tuple[tuple[str, Any], ...]:
        return tuple(
            (field.name, getattr(self, field.name))
            for field in self._fields(self)
        )

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        yield from self.items()

    def as_dict(self) -> dict[str, Any]:
        """
        Recursively convert this object into a plain ``dict``.

        Nested ``Serializable`` objects are converted recursively.
        Standard containers (lists, tuples, sets and dictionaries) are
        traversed recursively.
        """
        return {
            key: self._serialise_value(value)
            for key, value in self.items()
        }

    @classmethod
    def _serialise_value(cls, val: Any) -> Any:
        """Recursively convert a single value for ``as_dict`` using polymorphic class lookup."""
        if isinstance(val, Serializable):
            return val.as_dict()

        if isinstance(val, dict):
            return {
                key: cls._serialise_value(value)
                for key, value in val.items()
            }

        if isinstance(val, list):
            return [cls._serialise_value(v) for v in val]

        if isinstance(val, tuple):
            return tuple(cls._serialise_value(v) for v in val)

        if isinstance(val, set):
            return {cls._serialise_value(v) for v in val}

        try:
            return json_serial(val)
        except TypeError:
            # Fallback for standard primitives (int, float, str, bool, None)
            return val

    def to_json(self, indent: int | None = 2) -> str:
        """
        Serialise this object to a JSON string.

        Uses :func:`src.core.utils.json_serial` for types that are not
        natively JSON-serialisable (``datetime``, ``numpy`` scalars, ``Path``…).

        Parameters
        ----------
        indent : int, optional
            JSON indentation level (default 2).

        Returns
        -------
        str
        """
        from src.core.json import json_serial
        return json.dumps(self.as_dict(), default=json_serial, indent=indent)

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------

    def pretty(self) -> str:
        """Return a formatted multi-line representation of the object."""

        def format_item(val: Any, current_indent: int) -> str:
            spacing = " " * current_indent

            # If it's a nested dictionary, break lines and indent recursively
            if isinstance(val, dict):
                if not val:
                    return "{}"
                lines = ["{"]
                for k, v in sorted(val.items()):
                    sub_val = format_item(v, current_indent + 4)
                    lines.append(f"{spacing}    {k!r}: {sub_val},")
                lines.append(f"{spacing}}}")
                return "\n".join(lines)

            # If it's a list or tuple, keep it compact but clean
            elif isinstance(val, list | tuple):
                if not val:
                    return "[]" if isinstance(val, list) else "()"
                # If it's a short sequence of primitives, keep it on one line
                return str(val)

            # For everything else (strings, numbers, quantities), force a single line representation
            return repr(val)

        # Kick off the recursion using the object's serialized dictionary
        return format_item(self.as_dict(), current_indent=0)

    def inline_str(self) -> str:
        """
        Return a single-line string representation matching a standard dataclass __repr__,
        guaranteeing everything (including nested structures) stays strictly on one line.
        """
        fields = []

        for f in self._fields(self):
            val = getattr(self, f.name)

            if isinstance(val, Serializable):
                val_str = val.inline_str()
            elif isinstance(val, list | tuple | set):
                # Format sequences compactly by joining their elements' representations
                brackets = {list: ("[", "]"), tuple: ("(", ")"), set: ("{", "}")}
                b_open, b_close = brackets.get(type(val), ("(", ")"))

                elements = []
                for item in val:
                    if isinstance(item, Serializable):
                        elements.append(item.inline_str())
                    else:
                        elements.append(repr(item))
                val_str = f"{b_open}{', '.join(elements)}{b_close}"
            else:
                # Leaf primitive, Astropy Quantity, Path, etc.
                val_str = repr(val)

            fields.append(f"{f.name}={val_str}")

        return f"{self.__class__.__name__}({', '.join(fields)})"

    def __repr__(self) -> str:
        cls = type(self).__name__
        flds = self._fields(self)
        if not flds:
            return f"{cls}()"
        lines = [f"{cls}("]
        for f in flds:
            val = getattr(self, f.name)
            if isinstance(val, Serializable):
                # Split the child's multiline string and indent each line
                child_lines = repr(val).split("\n")

                lines.append(f"    {f.name}={child_lines[0]}")
                for line in child_lines[1:]:
                    lines.append(f"    {line}")
                lines[-1] = f"{lines[-1]},"

            else:
                lines.append(f"    {f.name}={val!r},")
        lines.append(")")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.__repr__()

    @staticmethod
    def _fields(obj: Any) -> tuple[Any, ...]:
        """
        Return field-likes describing *obj*'s attributes, in declaration (or assignment) order.

        Raises
        ------
        TypeError
            If *obj* is neither a dataclass instance nor an object
            exposing ``__dict__``/``__slots__`` state.
        """
        if dataclasses.is_dataclass(obj):
            return dataclasses.fields(obj)

        if hasattr(obj, "__dict__"):
            return tuple(_PlainField(name=name) for name in vars(obj))

        slots = getattr(type(obj), "__slots__", None)
        if slots:
            if isinstance(slots, str):
                slots = (slots,)
            return tuple(
                _PlainField(name=name) for name in slots if hasattr(obj, name)
            )

        raise TypeError(
            f"{type(obj).__name__} must be a dataclass, or expose "
            f"__dict__/__slots__, to inherit from Serializable."
        )
