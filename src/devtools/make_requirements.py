"""Generate and manage the project's Python requirements.

Workflow:
    1. Discover imported third-party packages with pipreqs.
    2. Map Python import names to their corresponding PyPI package names.
    3. Resolve and pin dependencies with uv pip compile.
    4. Optionally synchronize the current Python environment with uv pip sync.

Usage:
    Generate requirements.in and requirements.txt:
        python ./src/devtools/make_requirements.py

    Install/upgrade the tools used by this script, then generate requirements:
        python ./src/devtools/make_requirements.py --install-tools

    Install/upgrade tools, generate requirements, and synchronize the environment:
        python ./src/devtools/make_requirements.py --install-tools --sync

    Upgrade all resolved project dependencies:
        python ./src/devtools/make_requirements.py --upgrade

    Generate requirements and synchronize the environment:
        python ./src/devtools/make_requirements.py --sync

Files:
    requirements.in:
        Automatically discovered direct dependencies. Review this file and add
        dependencies that pipreqs cannot discover (for example, dynamic imports).

    requirements-constraints.txt:
        Optional version constraints. Constraints restrict versions of packages
        that are already required; they do not add packages to the environment.

    requirements.txt:
        Resolved, pinned dependencies used to install or synchronize the project.

Notes:
    - pipreqs discovers imports, not API compatibility or dynamically imported modules.
    - NAME_MAP converts import names to PyPI distribution names.
    - uv preserves existing pins in requirements.txt unless --upgrade is supplied.
    - Resolution targets Python 3.11 and the current operating system/platform.
    - --sync removes packages not listed in the generated synchronization file.
      The script temporarily preserves the tooling packages listed below.
"""

import os
import shutil
import subprocess
import sys
import platform
import sysconfig
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from src.cli.models import (
    CustomArgumentParser,
    CustomFormatter,
    print_args,
)
from src.cli.parsers import add_optional_parser

# ---------------------------------------------------------------------
# PATHS
# ---------------------------------------------------------------------

SCRIPT_PATH = Path(__file__).resolve()
PROJECT_ROOT = SCRIPT_PATH.parents[2]

REQUIREMENTS_IN = PROJECT_ROOT / "requirements.in"
REQUIREMENTS_TXT = PROJECT_ROOT / "requirements.txt"
REQUIREMENTS_CONSTRAINTS = PROJECT_ROOT / "requirements-constraints.txt"


# ---------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------

PYTHON_VERSION = platform.python_version()

# Packages installed/upgraded by --install-tools.
# setuptools is included because it may be needed by build backends and because
# its distutils-precedence.pth file requires the _distutils_hack module.
TOOL_PACKAGES = [
    "pipreqs",
    "uv",
    "packaging",
    "setuptools",
]

# Installed tooling preserved by --sync, when present in the current environment.
# wheel is preserved if installed, but is not installed solely for this script.
PRESERVED_PACKAGES = [
    "pip",
    "pipreqs",
    "uv",
    "packaging",
    "setuptools",
    "wheel",
]

# Directories excluded from dependency discovery.
IGNORE_PATHS = [
    "__pycache__",
    "Bash",
    "data",
    "input_examples",
    "log",
    "OpenPBS",
    "others",
    "outputs",
    "PowerShell",
    "python_compiled",
    ".git",
    ".venv",
    "build",
    "dist",
]

# Python import name -> PyPI distribution name.
# Keys are matched case-insensitively.
NAME_MAP = {
    "skimage": "scikit-image",
    "cv2": "opencv-python",
    "pil": "Pillow",
    "yaml": "PyYAML",
    "mpl_toolkits": "matplotlib",
    "cairo": "pycairo",
    "sunpy": "sunpy[all]",
}


# ---------------------------------------------------------------------
# TOOL UTILITIES
# ---------------------------------------------------------------------

def find_executable(name: str) -> str | None:
    """Find an executable on PATH or in this interpreter's scripts directory."""

    executable = shutil.which(name)
    if executable is not None:
        return executable

    scripts_dir = Path(sysconfig.get_path("scripts"))
    candidates = (
        scripts_dir / name,
        scripts_dir / f"{name}.exe",
    )

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    return None


def install_tools() -> None:
    """Upgrade pip, then install or upgrade this script's prerequisite tools."""

    print("\n--- Upgrading pip ---", flush=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            "pip",
        ],
        check=True,
    )

    print("\n--- Installing/upgrading prerequisite tools ---", flush=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            *TOOL_PACKAGES,
        ],
        check=True,
    )


def check_prerequisites() -> None:
    """Check that the required executables and Python package are available."""

    missing = [
        name
        for name in ("pipreqs", "uv")
        if find_executable(name) is None
    ]
    if missing:
        raise RuntimeError(
            f"Missing prerequisite executables: {', '.join(missing)}. "
            "Run this script with --install-tools."
        )

    try:
        import packaging.requirements  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "The 'packaging' package is missing. Run this script with --install-tools."
        ) from exc


def add_constraints(command: list[str]) -> None:
    """Append the optional constraints file to a uv pip compile command."""

    if REQUIREMENTS_CONSTRAINTS.is_file():
        print(f"Applying constraints: {REQUIREMENTS_CONSTRAINTS}", flush=True)
        command.extend(["--constraint", str(REQUIREMENTS_CONSTRAINTS)])
    elif REQUIREMENTS_CONSTRAINTS.exists():
        raise OSError(
            f"Constraints path exists but is not a regular file: "
            f"{REQUIREMENTS_CONSTRAINTS}"
        )


# ---------------------------------------------------------------------
# STEP 1: DEPENDENCY DISCOVERY
# ---------------------------------------------------------------------

def run_pipreqs() -> None:
    """Discover imported third-party packages and generate requirements.in."""

    print("\n--- Step 1: Running pipreqs ---", flush=True)

    pipreqs = find_executable("pipreqs")
    if pipreqs is None:
        raise RuntimeError("pipreqs executable not found.")

    command = [
        pipreqs,
        str(PROJECT_ROOT),
        "--force",
        "--encoding=utf-8",
        "--mode",
        "no-pin",
        "--savepath",
        str(REQUIREMENTS_IN),
        "--ignore",
        ",".join(IGNORE_PATHS),
    ]

    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


# ---------------------------------------------------------------------
# STEP 2: NORMALISE PACKAGE NAMES
# ---------------------------------------------------------------------

def normalize_requirements() -> None:
    """Map import names to PyPI names while preserving PEP 508 requirement data."""

    print("\n--- Step 2: Normalising requirements.in ---", flush=True)

    from packaging.requirements import InvalidRequirement, Requirement

    if not REQUIREMENTS_IN.is_file():
        raise FileNotFoundError(f"Requirements file not found: {REQUIREMENTS_IN}")

    cleaned: set[str] = set()

    with REQUIREMENTS_IN.open("r", encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            try:
                requirement = Requirement(line)
            except InvalidRequirement as exc:
                raise ValueError(
                    f"Invalid requirement on line {line_number} of {REQUIREMENTS_IN}: "
                    f"{line!r}"
                ) from exc

            mapped_name = NAME_MAP.get(
                requirement.name.casefold(),
                requirement.name,
            )
            mapped_requirement = Requirement(mapped_name)

            # Preserve any extras already present and add extras from NAME_MAP.
            extras = sorted(set(requirement.extras) | set(mapped_requirement.extras))
            normalised = mapped_requirement.name

            if extras:
                normalised += f"[{','.join(extras)}]"

            if requirement.url:
                normalised += f" @ {requirement.url}"
            else:
                normalised += str(requirement.specifier)

            if requirement.marker:
                normalised += f"; {requirement.marker}"

            cleaned.add(normalised)

    with REQUIREMENTS_IN.open("w", encoding="utf-8") as file:
        for requirement in sorted(cleaned, key=str.casefold):
            file.write(f"{requirement}\n")


# ---------------------------------------------------------------------
# STEP 3: RESOLVE AND PIN DEPENDENCIES
# ---------------------------------------------------------------------

def run_uv_compile(upgrade: bool = False) -> None:
    """Resolve dependencies and write the pinned requirements.txt."""

    print("\n--- Step 3: Compiling requirements.txt ---", flush=True)

    uv = find_executable("uv")
    if uv is None:
        raise RuntimeError("uv executable not found.")

    command = [
        uv,
        "pip",
        "compile",
        str(REQUIREMENTS_IN),
        "--python-version",
        PYTHON_VERSION,
        "--no-strip-extras",
        "--output-file",
        str(REQUIREMENTS_TXT),
    ]
    add_constraints(command)

    if upgrade:
        command.append("--upgrade")

    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


# ---------------------------------------------------------------------
# STEP 4: OPTIONAL ENVIRONMENT SYNCHRONISATION
# ---------------------------------------------------------------------

def get_preserved_package_requirements() -> list[str]:
    """Return exact pins for preservation packages installed in this interpreter."""

    requirements = []

    for package in PRESERVED_PACKAGES:
        try:
            installed_version = version(package)
        except PackageNotFoundError:
            continue

        requirements.append(f"{package}=={installed_version}")

    return requirements


def sync_environment() -> None:
    """Synchronize this interpreter with project requirements and preserve tooling."""

    print("\n--- Step 4: Synchronising environment ---", flush=True)

    uv = find_executable("uv")
    if uv is None:
        raise RuntimeError("uv executable not found.")

    preserved_requirements = get_preserved_package_requirements()

    with tempfile.TemporaryDirectory(prefix="requirements_sync_") as temp_dir:
        temp_dir = Path(temp_dir)
        sync_requirements = temp_dir / "requirements-sync.txt"

        if preserved_requirements:
            preserved_names = [
                requirement.split("==", 1)[0]
                for requirement in preserved_requirements
            ]
            print(
                "Preserving installed tools: " + ", ".join(preserved_names),
                flush=True,
            )

            preserved_file = temp_dir / "requirements-tools.in"
            preserved_file.write_text(
                "\n".join(preserved_requirements) + "\n",
                encoding="utf-8",
            )

            # Resolve the project lock together with the exact versions of tools
            # that are already installed in this environment.
            compile_command = [
                uv,
                "pip",
                "compile",
                str(REQUIREMENTS_TXT),
                str(preserved_file),
                "--python-version",
                PYTHON_VERSION,
                "--no-strip-extras",
                "--output-file",
                str(sync_requirements),
            ]
            add_constraints(compile_command)
            subprocess.run(compile_command, check=True, cwd=PROJECT_ROOT)
        else:
            shutil.copy2(REQUIREMENTS_TXT, sync_requirements)

        # uv pip sync removes packages not present in this temporary file.
        sync_command = [
            uv,
            "pip",
            "sync",
            # "--verbose",
            "--python",
            sys.executable,
            str(sync_requirements),
        ]

        print("\n--- Running uv pip sync ---", flush=True)
        subprocess.run(sync_command, check=True, cwd=PROJECT_ROOT)


# ---------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------

def main() -> None:
    parser = CustomArgumentParser(
        allow_abbrev=False,
        add_help=False,
        description="Generate and manage project requirements.",
        formatter_class=CustomFormatter
    )
    parser.add_argument(
        "--install-tools",
        action="store_true",
        help="Upgrade pip and install/upgrade pipreqs, uv, packaging, and setuptools.",
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Synchronize the current Python environment after compilation.",
    )
    parser.add_argument(
        "--upgrade",
        action="store_true",
        help="Upgrade all resolved project dependencies when compiling.",
    )
    add_optional_parser(parser)

    args = parser.parse_args()
    print_args(args)

    if not PROJECT_ROOT.is_dir():
        raise NotADirectoryError(f"Project directory does not exist: {PROJECT_ROOT}")

    os.chdir(PROJECT_ROOT)
    print(f"Project directory: {PROJECT_ROOT}", flush=True)

    if args.install_tools:
        install_tools()

    check_prerequisites()

    run_pipreqs()
    normalize_requirements()
    run_uv_compile(upgrade=args.upgrade)

    if args.sync:
        sync_environment()

    print("\nWorkflow complete:", flush=True)
    print(f"  - {REQUIREMENTS_IN}")
    print(f"  - {REQUIREMENTS_TXT}")
    if REQUIREMENTS_CONSTRAINTS.is_file():
        print(f"  - {REQUIREMENTS_CONSTRAINTS}")
    if args.sync:
        print("  - Python environment synchronised")


if __name__ == "__main__":
    main()
