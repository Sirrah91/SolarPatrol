"""Video Configuration."""
from argparse import Namespace
from typing import Self

from src.config.base import BaseConfig
from src.core.decorators import dataclass_model
from src.core.typing import as_literal
from src.core.types import VideoFormat
from src.visual.constants import VIDEO_FPS_DEFAULT, VIDEO_FRAME_STEP_DEFAULT, VIDEO_FORMAT_DEFAULT


@dataclass_model
class VideoConfig(BaseConfig):
    """Settings for video output."""
    fps: int = VIDEO_FPS_DEFAULT
    frame_step: int = VIDEO_FRAME_STEP_DEFAULT
    format: VideoFormat = VIDEO_FORMAT_DEFAULT
    calc_global_scaling: bool = False
    saturate_percentile: float = 100.0
    codec: str | None = None

    @classmethod
    def from_args(cls, args: Namespace) -> Self:
        return cls(
            fps=int(getattr(args, "video_fps", VIDEO_FPS_DEFAULT)),
            frame_step=int(getattr(args, "video_frame_step", VIDEO_FRAME_STEP_DEFAULT)),
            format=as_literal(getattr(args, "video_format", VIDEO_FORMAT_DEFAULT), VideoFormat),
            calc_global_scaling=bool(getattr(args, "video_calc_global_scaling", False)),
            saturate_percentile=float(getattr(args, "video_saturate_percentile", 100.0)),
            codec=getattr(args, "video_codec", None),
        )

    def collect_errors(self) -> list[str]:
        errors: list[str] = []
        if self.fps <= 0:
            errors.append(f"video fps must be > 0, got {self.fps!r}")
        if self.frame_step < 1:
            errors.append(f"video frame_step must be >= 1, got {self.frame_step!r}")
        if self.format not in ("mp4", "avi", "mkv"):
            errors.append(f"video format must be mp4/avi/mkv, got {self.format!r}")
        if not (0.0 < self.saturate_percentile <= 100.0):
            errors.append(
                f"video saturate_percentile must be in (0, 100], "
                f"got {self.saturate_percentile!r}"
            )

        return errors

    def validate(self) -> None:
        errors = self.collect_errors()
        self._collect_nested_errors(errors)
        self.raise_if_invalid(errors)
