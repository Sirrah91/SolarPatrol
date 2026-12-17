"""Video Generation from FITS Files."""
from datetime import datetime
from pathlib import Path
from subprocess import DEVNULL, PIPE, Popen, STDOUT

import cv2
import numpy as np
from tqdm import tqdm

from src.config.video import VideoConfig
from src.core.constants import PROJECT_DIR
from src.core.decorators import dataclass_model
from src.core.models import Serializable
from src.core.logging import get_logger
from src.core.types import VideoFormat, AnySolarArray
from src.grouping.models import FileTime
from src.io.fits import read_fits
from src.paths.filesystem import remove_if_exists
from src.paths.parsing import parse_path
from src.paths.output import OutputFile
from src.time.extraction import get_observation_times
from src.time.formatting import format_datetime_to_order
from src.time.parsing import parse_datetime
from src.visual.scaling import compute_global_minmax, normalize_frame

logger = get_logger("visual.video")

_FORMAT_CODECS_CV2: dict[str, list[str]] = {
    "mp4": ["mp4v", "avc1"],
    "avi": ["XVID"],
}
_FORMAT_CODECS_FFMPEG: dict[str, list[str]] = {
    "mp4": ["mpeg4", "libx264"],
    "avi": ["libxvid"],
    "mkv": ["libx264"],
}


# ---------------------------------------------------------------------------
# VideoSpec  shared parameters for both writer backends
# ---------------------------------------------------------------------------

@dataclass_model
class VideoSpec(Serializable):
    """
    Parameters shared by both writer backends.

    Collects the ten arguments that were previously threaded through
    ``**kwargs`` into ``_write_cv2`` and ``_write_ffmpeg``.
    """
    file_times: list[FileTime]
    output_path: Path
    fps: int
    width: int
    height: int
    fmt: VideoFormat
    codec: str | None
    global_min: float | None
    global_max: float | None

    def load_frame(self, file_time: FileTime) -> AnySolarArray:
        """Read, normalise, and annotate a single frame."""
        data = read_fits(parse_path(file_time.path)).data
        frame = normalize_frame(data, global_min=self.global_min, global_max=self.global_max)
        return add_timestamp(frame, parse_datetime(file_time.time), height=self.height)


# ---------------------------------------------------------------------------
# Frame helpers
# ---------------------------------------------------------------------------

def add_timestamp(
        frame: AnySolarArray,
        timestamp: datetime | str | None,
        *,
        height: int,
) -> AnySolarArray:
    """Draw an observation timestamp on a grayscale frame."""
    timestamp = parse_datetime(timestamp)

    if timestamp is None:
        return frame
    try:
        cv2.putText(
            frame,
            text=format_datetime_to_order(timestamp, order=0, dt_fmt="%Y-%m-%d %H:%M:%S"),
            org=(10, height - 30),
            fontFace=cv2.FONT_HERSHEY_SIMPLEX,
            fontScale=0.0008 * height,
            color=255, thickness=2, lineType=cv2.LINE_AA,
        )
    except Exception as exc:
        logger.warning(f"Could not annotate frame: {exc}")
    return frame


def check_codec(codec: str, fmt: str) -> bool:
    """Return ``True`` if OpenCV supports *codec* for *fmt*."""
    test_path = PROJECT_DIR / f"test.{fmt}"
    try:
        fourcc = cv2.VideoWriter_fourcc(*codec)
        # OpenCV requires a str path, not Path
        writer = cv2.VideoWriter(str(test_path), fourcc, 1, (100, 100), isColor=False)
        writer.write(np.zeros((100, 100), dtype=np.uint8))
        writer.release()
        success = test_path.exists() and test_path.stat().st_size > 0
        logger.debug(f"Codec '{codec}' / '{fmt}': {'ok' if success else 'unsupported'}")
        return success
    finally:
        remove_if_exists(test_path)


# ---------------------------------------------------------------------------
# Backend writers (module-level, not inner functions)
# ---------------------------------------------------------------------------

def _write_cv2(spec: VideoSpec) -> None:
    """Write video via OpenCV."""
    if spec.fmt not in _FORMAT_CODECS_CV2:
        raise ValueError(f"No default OpenCV codec for format '{spec.fmt}'")

    candidates = [spec.codec] if spec.codec else _FORMAT_CODECS_CV2[spec.fmt]
    fourcc = chosen = None
    for c in candidates:
        if len(c) == 4 and check_codec(c, spec.fmt):
            fourcc = cv2.VideoWriter_fourcc(*c)
            chosen = c
            break

    if fourcc is None:
        raise ValueError(f"No supported OpenCV codec for format '{spec.fmt}'")

    logger.debug(f"OpenCV writer: codec='{chosen}', format='{spec.fmt}'")
    video = cv2.VideoWriter(
        str(spec.output_path), fourcc, spec.fps,
        (spec.width, spec.height), isColor=False,
    )
    if not video.isOpened():
        raise RuntimeError(f"Failed to open OpenCV VideoWriter: {spec.output_path}")

    for file_time in tqdm(spec.file_times, total=len(spec.file_times), desc="Encoding"):
        video.write(spec.load_frame(file_time))
    video.release()


def _write_ffmpeg(spec: VideoSpec) -> None:
    """Write video via FFmpeg subprocess."""
    codec = spec.codec
    if codec is None:
        if spec.fmt not in _FORMAT_CODECS_FFMPEG:
            raise ValueError(f"No default FFmpeg codec for format '{spec.fmt}'")
        codec = _FORMAT_CODECS_FFMPEG[spec.fmt][0]

    logger.debug(f"FFmpeg writer: codec='{codec}', format='{spec.fmt}'")

    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "gray",
        "-s", f"{spec.width}x{spec.height}",
        "-r", str(spec.fps),
        "-i", "-",
        "-an",
        "-vcodec", codec,
        "-pix_fmt", "yuv420p",
        "-crf", "23",
        "-preset", "medium",
        str(spec.output_path),
    ]

    proc = Popen(cmd, stdin=PIPE, stdout=DEVNULL, stderr=STDOUT)
    try:
        assert proc.stdin is not None
        for file_time in tqdm(spec.file_times, total=len(spec.file_times), desc="Encoding"):
            proc.stdin.write(spec.load_frame(file_time).tobytes())

        proc.stdin.close()
        returncode = proc.wait()

        if returncode != 0:
            remove_if_exists(spec.output_path)
            raise RuntimeError(
                f"FFmpeg exited with status {returncode}"
            )

    except Exception as exc:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

        remove_if_exists(spec.output_path)
        raise RuntimeError(f"FFmpeg failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_video(
        filenames: list[Path],
        output_file: OutputFile,
        *,
        config: VideoConfig,
) -> OutputFile:
    """
    Create a grayscale video from a list of FITS files using unified configuration switches.

    Parameters
    ----------
    filenames : list[Path]
        Input FITS file paths to render into sequential frames.
    output_file : OutputFile
        Destination with group and permission settings. The required suffix
        extension is appended via :meth:`~OutputFile.with_suffix` if missing.
    config : VideoConfig
        Configuration object encapsulating framerates, sampling steps, codecs,
        and scaling switches.

    Returns
    -------
    OutputFile
        The successfully written video file wrapper.
    """
    if not isinstance(config.frame_step, (int, np.integer)) or config.frame_step < 1:
        raise ValueError("frame_step must be a positive integer.")

    filenames = filenames[::config.frame_step]
    if not filenames:
        raise ValueError("No input frames provided.")

    # Ensure correct extension via OutputFile.with_suffix  no raw string ops
    output_file = output_file.with_suffix(config.format)
    output_file.ensure_parent()

    logger.info(f"Creating video: {len(filenames)} frames @ {config.fps} FPS -> {output_file}")

    global_min = global_max = None
    if config.calc_global_scaling:
        global_min, global_max = compute_global_minmax(
            filenames, saturate_percentile=config.saturate_percentile
        )

    first = read_fits(filenames[0]).data
    h, w = first.shape
    times = get_observation_times(filenames, hdu_index=-1, use_fast_algorithms=True)

    file_times = FileTime.from_lists(filenames, times)

    spec = VideoSpec(
        file_times=file_times,
        output_path=output_file.path,
        fps=config.fps,
        width=w,
        height=h,
        fmt=config.format,
        codec=config.codec,
        global_min=global_min,
        global_max=global_max,
    )

    remove_if_exists(spec.output_path)

    try:
        _write_ffmpeg(spec)
    except Exception as exc:
        logger.warning(f"FFmpeg failed; falling back to OpenCV: {exc}")
        _write_cv2(spec)

    output_file.secure()
    logger.info(f"Video saved: {output_file}")
    return output_file
