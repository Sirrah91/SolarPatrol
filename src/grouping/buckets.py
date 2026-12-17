"""Splitting a chronologically-ordered list[FileTime] into N buckets.

Two independent notions of "equal share" are supported:

    compute_time_buckets    equal-duration segments of wall-clock time,
                             with soft borrowing + a hard guarantee against
                             empty segments caused by observation gaps.

    compute_count_buckets   equal-count segments by sorted index -- ignores
                             timestamps entirely beyond sorting, so gaps in
                             observation cadence don't matter and buckets
                             can never be empty (given n >= parts).

Use ``compute_buckets(strategy=...)`` to select one by name at the call site.
"""
import bisect
import enum

from src.grouping.models import FileTime


class BucketStrategy(enum.Enum):
    """How to divide a sorted list[FileTime] into ``parts`` buckets."""
    TIME = "time"
    COUNT = "count"


def compute_time_buckets(
        file_times: list[FileTime],
        parts: int,
        *,
        borrow_fraction: float = 0.05,
        min_borrow: int = 1,
) -> list[list[FileTime]]:
    """
    Split ``file_times`` into ``parts`` equal-duration time segments.

    Segments are first cut strictly by time. Any segment left empty (e.g.
    an observation gap) then absorbs items from its immediate neighbours --
    ``max(min_borrow, borrow_fraction * neighbour_size)`` items, taken from
    whichever end of the neighbour borders the empty segment::

        bucket i-1     bucket i    bucket i+1        (time-based cut)
        xxxxxxxxxxx    ---         yyyyyyyyyyyyy

        bucket i-1     bucket i    bucket i+1        (after borrowing)
        xxxxxxxx       xx---yy     yyyyyyyyyyy

    As a final, unconditional safety net, boundaries are then clamped so
    every segment has room for at least one item -- this guarantees
    exactly ``parts`` non-empty buckets whenever ``len(file_times) >=
    parts``, regardless of how unevenly the observations are clustered
    (the soft borrowing step above can't always reach far enough on its
    own, e.g. several empty/singleton segments in a row).

    Use when you want segments to reflect real elapsed time -- e.g. "one
    representative image roughly every N minutes" -- even if that means
    some segments end up thin because fewer images were captured then.

    Parameters
    ----------
    file_times
        Candidate images. All must have a resolved ``time`` (see
        ``FileTime.is_valid``) -- filter beforehand if needed.
    parts
        Number of equal-duration segments. Must be <= ``len(file_times)``.
    borrow_fraction
        Fraction of a donor segment's items offered to an empty neighbour.
    min_borrow
        Minimum items offered per side, provided the donor can spare them.

    Returns
    -------
    list[list[FileTime]]
        Exactly ``parts`` buckets, each sorted by time and each non-empty.
    """
    if parts <= 0:
        raise ValueError("'parts' must be positive.")

    items = sorted(file_times, key=lambda ft: ft.time_unix)
    n = len(items)
    if n < parts:
        raise ValueError(f"Need at least {parts} file_times, got {n}.")

    times = [ft.time_unix for ft in items]
    t_min, t_max = times[0], times[-1]

    # --- 1. Time-based cut points --------------------------------------
    if t_max == t_min:
        boundaries = [round(i * n / parts) for i in range(parts + 1)]
    else:
        segment = (t_max - t_min) / parts
        boundaries = (
            [0]
            + [bisect.bisect_left(times, t_min + i * segment) for i in range(1, parts)]
            + [n]
        )

    # --- 2. Soft rebalancing: borrow from richer neighbours ------------
    for i in range(parts):
        if boundaries[i + 1] - boundaries[i] > 0:
            continue

        left_size = boundaries[i] - boundaries[i - 1] if i > 0 else 0
        right_size = boundaries[i + 2] - boundaries[i + 1] if i + 1 < parts else 0

        take_left = min(max(0, left_size - 1), max(min_borrow, round(borrow_fraction * left_size)))
        take_right = min(max(0, right_size - 1), max(min_borrow, round(borrow_fraction * right_size)))

        boundaries[i] -= take_left
        boundaries[i + 1] += take_right

    # --- 3. Hard guarantee: clamp so every segment has room ------------
    # Independent of how step 2 left things -- always achievable since
    # n >= parts was checked above.
    for i in range(1, parts):
        lo = boundaries[i - 1] + 1
        hi = n - (parts - i)
        boundaries[i] = min(max(boundaries[i], lo), hi)

    return [items[boundaries[i]:boundaries[i + 1]] for i in range(parts)]


def compute_count_buckets(
        file_times: list[FileTime],
        parts: int,
) -> list[list[FileTime]]:
    """
    Split ``file_times`` into ``parts`` equal-count segments by sorted index.

    Ignores actual timestamps beyond sorting -- e.g. with ``n=10,
    parts=3``, bucket sizes are ``[4, 3, 3]`` (the remainder is
    distributed one-per-bucket to the earliest segments). Since
    membership depends only on index, no segment can be empty as long as
    ``n >= parts``, so no borrowing step is needed.

    Use when you mainly care about even *sampling density* -- e.g.
    "roughly every Kth image" -- and don't need segments to reflect equal
    wall-clock spans. Well suited to roughly-uniform observation cadence;
    if cadence is uneven, segments will span very different durations
    (a dense cluster yields a short-duration bucket, a sparse stretch a
    long one) even though item counts stay balanced.

    Parameters
    ----------
    file_times
        Candidate images. All must have a resolved ``time`` (see
        ``FileTime.is_valid``) -- filter beforehand if needed.
    parts
        Number of equal-count segments. Must be <= ``len(file_times)``.

    Returns
    -------
    list[list[FileTime]]
        Exactly ``parts`` buckets, each sorted by time and each non-empty.
    """
    if parts <= 0:
        raise ValueError("'parts' must be positive.")

    items = sorted(file_times, key=lambda ft: ft.time_unix)
    n = len(items)
    if n < parts:
        raise ValueError(f"Need at least {parts} file_times, got {n}.")

    base, remainder = divmod(n, parts)
    buckets: list[list[FileTime]] = []
    start = 0
    for i in range(parts):
        size = base + (1 if i < remainder else 0)
        buckets.append(items[start:start + size])
        start += size

    return buckets


def compute_buckets(
        file_times: list[FileTime],
        parts: int,
        *,
        strategy: BucketStrategy = BucketStrategy.TIME,
        borrow_fraction: float = 0.05,
        min_borrow: int = 1,
) -> list[list[FileTime]]:
    """
    Dispatch to :func:`compute_time_buckets` or :func:`compute_count_buckets`
    based on ``strategy``.

    ``borrow_fraction`` / ``min_borrow`` are ignored for
    ``BucketStrategy.COUNT`` (count buckets can't be empty, so there's
    nothing to borrow for).
    """
    if strategy is BucketStrategy.TIME:
        return compute_time_buckets(
            file_times, parts, borrow_fraction=borrow_fraction, min_borrow=min_borrow,
        )
    elif strategy is BucketStrategy.COUNT:
        return compute_count_buckets(file_times, parts)
    else:
        raise ValueError(f"Unknown bucket strategy: {strategy!r}")
