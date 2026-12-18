"""Combine project source files into a single text file."""

import configparser
import re
import tomllib

from pathlib import Path

from src.cli.models import (
    CustomArgumentParser,
    CustomFormatter,
    print_args,
)
from src.cli.parsers import add_optional_parser


DEFAULT_FILE_REGEX = r".*\.py$"

DEFAULT_EXCLUDE_DIRS = (
    ".git",
    ".venv",
    "venv",
    "env",
    ".idea",
    "graphic_output",
    "log",
    "OpenPBS",
    "python_compiled",
    "Bash", "PowerShell",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "site-packages",
    ".mypy_cache",
    ".pytest_cache",
    ".ipynb_checkpoints",
)


def get_project_name(project_dir: Path) -> str:
    """Determine the project name from available project metadata."""

    # Try pyproject.toml.
    pyproject = project_dir / "pyproject.toml"

    if pyproject.is_file():
        try:
            with pyproject.open("rb") as file:
                data = tomllib.load(file)

            name = data.get("project", {}).get("name")
            if name:
                return name

        except (OSError, ValueError):
            pass

    # Try setup.cfg.
    setup_cfg = project_dir / "setup.cfg"

    if setup_cfg.is_file():
        config = configparser.ConfigParser()

        try:
            config.read(setup_cfg, encoding="utf-8")
            name = config.get("metadata", "name", fallback=None)

            if name:
                return name

        except (OSError, configparser.Error):
            pass

    # Fall back to the project directory name.
    return project_dir.name


def collect_files(
        project_dir: Path,
        include_dirs: list[Path],
        file_regex: str,
        exclude_dirs: tuple[str, ...],
        output_file: Path,
) -> list[Path]:
    """Collect project files matching the requested regular expression."""

    pattern = re.compile(file_regex)
    files = set()

    for include_dir in include_dirs:
        search_dir = (project_dir / include_dir).resolve()

        if not search_dir.is_relative_to(project_dir):
            raise ValueError(f"Directory outside project: {include_dir}")

        if not search_dir.is_dir():
            raise ValueError(f"Directory does not exist: {include_dir}")

        for file in search_dir.rglob("*"):
            if not file.is_file():
                continue

            relative_path = file.relative_to(project_dir)

            if any(part in exclude_dirs for part in relative_path.parts[:-1]):
                continue

            if file.resolve() == output_file.resolve():
                continue

            if pattern.search(relative_path.as_posix()):
                files.add(file)

    return sorted(
        files,
        key=lambda f: f.relative_to(project_dir).as_posix(),
    )


def combine_files(
        project_dir: Path,
        files: list[Path],
        output_file: Path,
) -> None:
    """Combine collected files into a single UTF-8 text file."""

    output = []

    # ------------------------------------------------------------------
    # Index
    # ------------------------------------------------------------------

    output.append(f"%%%%% INDEX ({len(files)} files) %%%%%\n")

    for i, file in enumerate(files, start=1):
        relative_path = file.relative_to(project_dir).as_posix()

        output.append(
            f"% {i:3}. {relative_path}  ({file.stat().st_size} bytes)\n"
        )

    output.append("\n")

    # ------------------------------------------------------------------
    # File contents
    # ------------------------------------------------------------------

    for file in files:
        relative_path = file.relative_to(project_dir).as_posix()

        # Preserve the original line endings.
        content = file.read_bytes().decode("utf-8")

        if not content.endswith("\n"):
            content += "\n"

        output.append(f"%%%%% FILE: {relative_path} %%%%%\n")
        output.append(content)
        output.append(f"%%%%% END FILE: {relative_path} %%%%%\n\n")

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_bytes("".join(output).encode("utf-8"))


def main() -> None:
    parser = CustomArgumentParser(
        allow_abbrev=False,
        add_help=False,
        description="Combine project source files into a single text file.",
        formatter_class=CustomFormatter
    )

    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path("."),
        help="Project root directory (default: current directory).",
    )

    parser.add_argument(
        "--file-regex",
        type=str,
        default=DEFAULT_FILE_REGEX,
        help=f"Regular expression for selecting files (default: {DEFAULT_FILE_REGEX}).",
    )

    parser.add_argument(
        "--include-dirs",
        nargs="+",
        type=Path,
        default=[Path(".")],
        help="Directories to include (default: project root).",
    )

    parser.add_argument(
        "--exclude-dirs",
        nargs="*",
        default=DEFAULT_EXCLUDE_DIRS,
        help="Directory names to exclude.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output file (default: <project_name>.txt).",
    )

    add_optional_parser(parser)

    args = parser.parse_args()
    print_args(args)

    project_dir = args.source_dir.resolve()

    if not project_dir.is_dir():
        parser.error(f"Source directory does not exist: {project_dir}")

    project_name = get_project_name(project_dir)

    output_file = args.output or Path(f"{project_name}.txt")

    if not output_file.is_absolute():
        output_file = Path.cwd() / output_file

    files = collect_files(
        project_dir=project_dir,
        include_dirs=args.include_dirs,
        file_regex=args.file_regex,
        exclude_dirs=tuple(args.exclude_dirs),
        output_file=output_file,
    )

    if not files:
        print("No matching files found.")
        return

    combine_files(
        project_dir=project_dir,
        files=files,
        output_file=output_file,
    )

    print(f"Project: {project_name}")
    print(f"Files:   {len(files)}")
    print(f"Output:  {output_file.resolve()}")


if __name__ == "__main__":
    main()
