from typing import TypeVar, get_args, cast, overload, Iterable, Literal, Any

T = TypeVar("T")


def as_literal(
        value: str,
        literal_type: type[T]
) -> T:
    """Validate that *value* is one of the allowed Literal members and cast."""
    allowed = get_args(literal_type)
    if value not in allowed:
        raise ValueError(
            f"Invalid value {value!r}. Expected one of: {allowed}"
        )
    return cast(T, value)


@overload
def as_typed_tuple(value: Iterable, dtype: type[T], n: Literal[2]) -> tuple[T, T]: ...


@overload
def as_typed_tuple(value: Iterable, dtype: type[T], n: Literal[3]) -> tuple[T, T, T]: ...


@overload
def as_typed_tuple(value: Iterable, dtype: type[T], n: Literal[4]) -> tuple[T, T, T, T]: ...


def as_typed_tuple(
        value: Iterable,
        dtype: type[T],
        *,
        n: int
) -> tuple:
    result = tuple(map(dtype, value))
    if len(result) != n:
        raise ValueError(f"Expected {n}-element tuple, got {len(result)}: {value!r}")
    return result


def as_optional_float(val: Any) -> float | None:
    return float(val) if val is not None else None
