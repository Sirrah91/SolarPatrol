import inspect
from typing import Callable, Any


def get_optional_kwargs(func: Callable[[Any], Any]) -> dict[Any, Any]:
    """
    Extract a dictionary of optional keyword arguments (with their default values)
    from a function's signature.

    Parameters
    ----------
    func : callable
        The function to inspect.

    Returns
    -------
    dict
        Dictionary of keyword argument names and their default values.
    """
    signature = inspect.signature(func)
    return {
        k: v.default
        for k, v in signature.parameters.items()
        if v.default is not inspect.Parameter.empty
    }
