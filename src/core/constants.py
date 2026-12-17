import numpy as np
from pathlib import Path

# ---------------------------------------------------------------------------
# Directories
# ---------------------------------------------------------------------------

#: Root of the project.
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent

#: Backup location.
BACKUP_DIR: Path = Path("/nfsscratch/david/backup/SolarPatrol")

#: Standard subdirectory names to be backing up.
SUBDIRS: dict[str, str] = {
    "src": "src",
    "scripts": "scripts",
    "tests": "tests",
    "OpenPBS": "OpenPBS",
    "Bash": "Bash",
    "PowerShell": "PowerShell",
    "input_examples": "input_examples",
    "others": "others",
}

# ---------------------------------------------------------------------------
# Output shapes
# ---------------------------------------------------------------------------

#: (rows, cols) for FITS output.
TARGET_SHAPE: tuple[int, int] = (4096, 4096)

#: Output field of view size in solar radii for event mode.
OUTPUT_FOV_FACTOR_EVENT: float = 4.5

#: Output field of view size in solar radii for SWESNET mode.
OUTPUT_FOV_FACTOR_SWESNET: float = 2.5

# ---------------------------------------------------------------------------
# Execution defaults
# ---------------------------------------------------------------------------

#: Default number of parallel worker processes to fall back on.
MAX_WORKERS_DEFAULT: int = 4

#: The absolute hard ceiling for concurrent workers, regardless of host capacity.
MAX_WORKERS_LIMIT: int = 4

#: Default index from which file lists are sliced when replaying a run (1-based).
START_INDEX_DEFAULT: int = 1

#: Force fast algorithms
USE_FAST_ALGORITHMS_DEFAULT: bool = False

#: How many representative images to select
PARTS_DEFAULT: int = 4

# ---------------------------------------------------------------------------
# Numeric types and constants
# ---------------------------------------------------------------------------

#: Default floating-point dtype for fits_image arrays.
FP: type = np.float32

#: Default integer dtype for raw camera data.
IP: type = np.int32

#: Small epsilon used to avoid division by zero.
NUM_EPS: float = 1e-6

#: Background / fill value written to off-disk pixels.
BACKGROUND_VALUE_DEFAULT: float | None = None  # None to not modify background
FILL_VALUE_DEFAULT: float = np.nan
