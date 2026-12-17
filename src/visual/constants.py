"""Visual Constants."""
from src.core.types import FigureFormat, VideoFormat

# ---------------------------------------------------------------------------
# JPEG / figure output
# ---------------------------------------------------------------------------

FIGURE_SIZE_DEFAULT: tuple[int, int] = (8, 8)
MAX_PREVIEW_DIM_DEFAULT: int = 1024
FIGURE_FORMAT_DEFAULT: FigureFormat = "jpg"
JPEG_QUALITY_DEFAULT: int = 85
JPEG_SUBSAMPLING_DEFAULT: int = 2  # 4:2:0  fine for a fast, small preview
JPEG_OPTIMIZE_DEFAULT: bool = False
JPEG_PROGRESSIVE_DEFAULT: bool = False

# ---------------------------------------------------------------------------
# Video output
# ---------------------------------------------------------------------------

VIDEO_FPS_DEFAULT: int = 24
VIDEO_FRAME_STEP_DEFAULT: int = 1
VIDEO_FORMAT_DEFAULT: VideoFormat = "mp4"
