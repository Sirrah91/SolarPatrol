"""Output Path Management."""
from pathlib import Path
from typing import Self

from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.core.logging import get_logger
from src.paths.filesystem import (
    mkdir,
    is_writable_directory,
    apply_permissions,
    ensure_readable_directory,
)
from src.paths.parsing import parse_path

logger = get_logger("paths.output")


@dataclass_model
class OutputFile(Serializable):
    path: Path
    group: str
    file_mode: int

    def ensure_parent(self) -> None:
        """Create the parent directory if it does not exist."""
        mkdir(self.path, is_file_path=True)

    def secure(self) -> None:
        """Apply group ownership and permission bits."""
        apply_permissions(self.path, self.group, mode=self.file_mode)

    def with_suffix(self, suffix: str) -> Self:
        """Return a new :class:`OutputFile` whose path ends with *suffix*."""
        suffix = suffix.lstrip(".")
        new_path = (
            self.path if self.path.suffix == f".{suffix}"
            else self.path.with_suffix(f".{suffix}")
        )
        return OutputFile(path=new_path, group=self.group, file_mode=self.file_mode)

    @property
    def basename(self) -> str:
        return self.path.name

    def __str__(self) -> str:
        return str(self.path)


# ---------------------------------------------------------------------------
# Single output directory
# ---------------------------------------------------------------------------

@dataclass_model
class OutputDirectory(Serializable):
    """
    A single output directory with its associated permission settings.

    All filesystem operations are delegated to standalone functions from
    ``paths.filesystem``; the methods here are thin wrappers that supply
    ``self.path``, ``self.group``, and the relevant mode from ``self``.
    """
    path: Path
    group: str
    dir_mode: int
    file_mode: int

    # ------------------------------------------------------------------
    # Directory operations
    # ------------------------------------------------------------------

    def mkdir(self) -> None:
        """Create the directory (and parents) if it does not exist."""
        mkdir(self.path)

    def joinpath(self, *parts: str | Path) -> Self:
        """Return a new output directory with additional path components."""
        return OutputDirectory(
            path=self.path.joinpath(*parts),
            group=self.group,
            dir_mode=self.dir_mode,
            file_mode=self.file_mode,
        )

    def apply_permissions(self) -> None:
        """Apply group ownership and permission bits to the directory."""
        apply_permissions(self.path, self.group, mode=self.dir_mode)

    def prepare(self) -> None:
        """Create directory then apply permissions  always done together."""
        self.mkdir()
        self.apply_permissions()

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    @property
    def is_writable(self) -> bool:
        """``True`` if the directory exists and is writable."""
        return is_writable_directory(self.path)

    def ensure_readable(self) -> Path:
        """Validate that the directory exists and is readable, or raise."""
        return ensure_readable_directory(self.path)

    # ------------------------------------------------------------------
    # Ergonomics
    # ------------------------------------------------------------------

    def __truediv__(self, name: str) -> OutputFile:
        """Build a file path inside this directory: ``output_dir / filename``."""
        return OutputFile(
            path=self.path / name,
            group=self.group,
            file_mode=self.file_mode,
        )

    def __str__(self) -> str:
        return str(self.path)


# ---------------------------------------------------------------------------
# Collected output directories for one pipeline_OLD run
# ---------------------------------------------------------------------------

@dataclass_model
class OutputDirectories(Serializable):
    """
    Resolved output directory layout for a single pipeline_OLD run.

    All four directories carry the same group and permission settings.
    Multiple logical outputs (video, txt) may point to the same physical
    directory  ``all_dirs`` deduplicates before any filesystem operation.

    Usage::

        outputs = resolve_output_directories(config.output_dir)
        fits_file = outputs.fits / f"{stem}.fits"
        fits_file.secure()
    """
    fits: OutputDirectory
    jpg: OutputDirectory
    video: OutputDirectory
    txt: OutputDirectory

    @property
    def all_dirs(self) -> tuple[OutputDirectory, ...]:
        """Unique directories in declaration order."""
        seen: set[Path] = set()
        ordered: list[OutputDirectory] = []
        for d in (self.fits, self.jpg, self.video, self.txt):
            if d.path not in seen:
                seen.add(d.path)
                ordered.append(d)
        return tuple(ordered)

    def prepare_all(self) -> None:
        """``mkdir`` + ``apply_permissions`` on every unique directory."""
        for d in self.all_dirs:
            d.prepare()

    def __str__(self) -> str:
        return (
            f"fits={self.fits}, "
            f"jpg={self.jpg}, "
            f"video={self.video}, "
            f"txt={self.txt}"
        )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def resolve_output_directories(
        output_dir: Path | str,
        *,
        group: str,
        dir_mode: int,
        file_mode: int,
) -> OutputDirectories:
    """
    Resolve, create, and permission all output directories for one pipeline run.

    Raises
    ------
    PermissionError
        If *output_dir* cannot be created or is not writable.  The pipeline
        requires a confirmed writable location before processing begins;
        there is no silent fallback.
    """
    base = parse_path(output_dir)
    try:
        mkdir(base)
    except (PermissionError, OSError) as exc:
        raise PermissionError(f"Cannot create output directory: {base}") from exc

    if not is_writable_directory(base):
        raise PermissionError(f"Output directory is not writable: {base}")

    def _make(path: Path) -> OutputDirectory:
        return OutputDirectory(
            path=path.expanduser(),
            group=group,
            dir_mode=dir_mode,
            file_mode=file_mode,
        )

    outputs = OutputDirectories(
        fits=_make(base),
        jpg=_make(parse_path(f"{base}_jpg")),
        video=_make(base),
        txt=_make(base),
    )
    outputs.prepare_all()

    logger.debug(f"Output directories resolved: {outputs}")

    return outputs
