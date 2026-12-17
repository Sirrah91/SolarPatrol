"""
Reusable, in-place CLI argument-group builders.

Each ``add_*_parser(parser)`` function mutates ``parser`` by attaching one
argument group, mirroring the group name and flags already established in
run_processing.py. Scripts call these directly on their own parser instead
of duplicating ``add_argument`` blocks:

    parser = CustomArgumentParser(...)
    add_basic_parser(parser)
    add_video_parser(parser)
    add_optional_parser(parser)
"""
import argparse
from typing import get_args

from src.clouds.constants import MAXDARK_DEFAULT
from src.core.constants import (
    BACKGROUND_VALUE_DEFAULT,
    FILL_VALUE_DEFAULT,
    MAX_WORKERS_DEFAULT,
)
from src.core.types import EventType, FitsSaveMode, FitsTargetType, ProcessingMode, SharpnessMethod, VideoFormat
from src.events.constants import EVENT_TYPES_DEFAULT, MIN_FLARE_CLASS_DEFAULT
from src.grouping.constants import (
    DT_SEC_QUIET_DEFAULT,
    DT_SEC_PRECURSOR_DEFAULT,
    DT_SEC_IMPULSIVE_DEFAULT,
    DT_SEC_DECAY_DEFAULT,
    DT_SEC_POST_DECAY_DEFAULT,
    DURATION_BEFORE_EVENT_DEFAULT,
    DURATION_AFTER_EVENT_DEFAULT,
    DT_SEC_PRECURSOR_OTHER_DEFAULT,
    DT_SEC_OTHER_DEFAULT,
    DT_SEC_POST_DECAY_OTHER_DEFAULT,
    DURATION_BEFORE_EVENT_OTHER_DEFAULT,
    DURATION_AFTER_EVENT_OTHER_DEFAULT
)
from src.masks.constants import MAX_FACTOR_DEFAULT, OTSU_FACTOR_DEFAULT, PROMINENCE_THRESHOLD_DEFAULT
from src.quality.constants import SHARPNESS_METHOD_DEFAULT
from src.visual.constants import (
    FIGURE_FORMAT_DEFAULT,
    FIGURE_SIZE_DEFAULT,
    JPEG_OPTIMIZE_DEFAULT,
    JPEG_PROGRESSIVE_DEFAULT,
    JPEG_QUALITY_DEFAULT,
    JPEG_SUBSAMPLING_DEFAULT,
    MAX_PREVIEW_DIM_DEFAULT,
    VIDEO_FORMAT_DEFAULT,
    VIDEO_FPS_DEFAULT,
    VIDEO_FRAME_STEP_DEFAULT,
)


def add_optional_parser(parser: argparse.ArgumentParser, ) -> None:
    """``-h/--help`` and ``--debug``."""
    opt = parser.add_argument_group("optional arguments")
    opt.add_argument("--debug", action="store_true",
                     help="Print verbose debugging logs to the terminal.")
    opt.add_argument("-h", "--help", action="help",
                     default=argparse.SUPPRESS,
                     help="Show this help message and exit.")


def add_basic_parser(parser: argparse.ArgumentParser) -> None:
    """Top-level processing behavior: mode, workers, overwrite/delete flags, time window."""
    basic = parser.add_argument_group("basic options")
    basic.add_argument("--overwrite_processed_fits", action="store_true",
                       help="Overwrite existing processed FITS files.")
    basic.add_argument("--delete_raw_data", action="store_true",
                       help="Delete raw input files after processing.")
    basic.add_argument("--from_time", default=[], nargs="+",
                       help="Start time for data selection (ISO format).")
    basic.add_argument("--to_time", default=[], nargs="+",
                       help="End time for data selection (ISO format).")
    basic.add_argument("--target_shape", default=["auto"], nargs="+",
                       help="Output fits_image shape (rows cols), 'auto', or 'max'.")
    basic.add_argument("--sharpness_method", default=SHARPNESS_METHOD_DEFAULT,
                       choices=get_args(SharpnessMethod),
                       help="Algorithm used to compute fits_image sharpness.")
    basic.add_argument("--use_fast_algorithms", action="store_true",
                       help="Use faster but less precise algorithms.")
    basic.add_argument("--max_workers", default=str(MAX_WORKERS_DEFAULT), nargs=1,
                       help="Parallel workers for fits_image scoring.")
    basic.add_argument("--mode", default="event", nargs=1,
                       choices=get_args(ProcessingMode),
                       help="Processing mode.")
    basic.add_argument("--upload_to_swesnet", action="store_true",
                       help="Upload generated files to SWESNET after processing.")
    basic.add_argument("--start_from_index", type=int, default=1, nargs=1,
                       help="Start from this group index (1-based).")
    basic.add_argument("--max_input_frames", default=None, nargs=1,
                       help="Limit the number of input frames (leave blank = no limit).")


def add_disk_parser(parser: argparse.ArgumentParser) -> None:
    """Disk-detection thresholding options."""
    disk = parser.add_argument_group("disk detection")
    disk.add_argument("--max_factor", default=str(MAX_FACTOR_DEFAULT), nargs=1,
                      help="Scaling factor for disk-threshold (99.5th percentile).")
    disk.add_argument("--otsu_factor", default=str(OTSU_FACTOR_DEFAULT), nargs=1,
                      help="Scaling factor for Otsu threshold in disk detection.")
    disk.add_argument("--prominence_threshold", default=str(PROMINENCE_THRESHOLD_DEFAULT), nargs=1,
                      help="Signal-above-background threshold for slow radial-median masking.")


def add_event_parser(parser: argparse.ArgumentParser) -> None:
    """HEK event provider and cadence/grouping window options."""
    ev = parser.add_argument_group("event options")
    ev.add_argument("--hek_table_file", default=[], nargs="+",
                    help="Path to a local HEK-style event file.")
    ev.add_argument("--event_types", default=EVENT_TYPES_DEFAULT, nargs="+",
                    choices=get_args(EventType),
                    help="HEK event type codes to query.")
    ev.add_argument("--min_flare_class", default=MIN_FLARE_CLASS_DEFAULT, nargs=1,
                    help="Minimum GOES flare class (e.g. 'C2.0').")

    ev.add_argument("--dt_sec_all", default="auto", nargs=1,
                    help="Cadence for all phases [s] ('auto' uses phase-specific values).")
    ev.add_argument("--dt_sec_quiet", default=str(DT_SEC_QUIET_DEFAULT), nargs=1,
                    help="Cadence for quiet periods [s] (NaN = skip).")

    ev.add_argument("--dt_sec_precursor", default=str(DT_SEC_PRECURSOR_DEFAULT), nargs=1,
                    help="FL precursor cadence, before flare start [s] (NaN = skip).")
    ev.add_argument("--dt_sec_impulsive", default=str(DT_SEC_IMPULSIVE_DEFAULT), nargs=1,
                    help="FL impulsive-phase cadence, from start to peak [s] (NaN = skip).")
    ev.add_argument("--dt_sec_decay", default=str(DT_SEC_DECAY_DEFAULT), nargs=1,
                    help="FL decay-phase cadence, from peak to end [s] (NaN = skip).")
    ev.add_argument("--dt_sec_post_decay", default=str(DT_SEC_POST_DECAY_DEFAULT), nargs=1,
                    help="FL post-decay cadence, after flare end [s] (NaN = skip).")
    ev.add_argument("--duration_before_event_sec", default=str(DURATION_BEFORE_EVENT_DEFAULT), nargs=1,
                    help="FL precursor window before flare start [s].")
    ev.add_argument("--duration_after_event_sec", default=str(DURATION_AFTER_EVENT_DEFAULT), nargs=1,
                    help="FL post-decay window after flare end [s].")

    ev.add_argument("--dt_sec_precursor_other", default=str(DT_SEC_PRECURSOR_OTHER_DEFAULT), nargs=1,
                    help="Non-FL precursor cadence, before event start [s] (NaN = skip).")
    ev.add_argument("--dt_sec_other", default=str(DT_SEC_OTHER_DEFAULT), nargs=1,
                    help="Non-FL cadence during the event [s] (NaN = skip).")
    ev.add_argument("--dt_sec_post_decay_other", default=str(DT_SEC_POST_DECAY_OTHER_DEFAULT), nargs=1,
                    help="Non-FL post-decay cadence, after event end [s] (NaN = skip).")
    ev.add_argument("--duration_before_other_event_sec", default=str(DURATION_BEFORE_EVENT_OTHER_DEFAULT), nargs=1,
                    help="Non-FL post-decay cadence, after event end [s] (NaN = skip).")
    ev.add_argument("--duration_after_other_event_sec", default=str(DURATION_AFTER_EVENT_OTHER_DEFAULT), nargs=1,
                    help="Non-FL post-decay window after event end [s] (NaN = skip).")


def add_cloud_parser(parser: argparse.ArgumentParser) -> None:
    """Cloud-score options."""
    cl = parser.add_argument_group("cloud options")
    cl.add_argument("--use_cloud_cache", action="store_true",
                    help="Skip pixel computing if historical analysis entries exist in log file.")
    cl.add_argument("--clouds_threshold", default="auto", nargs=1,
                    help="Maximum accepted cloud score ('auto' = mode-dependent).")
    cl.add_argument("--max_dark", default=str(MAXDARK_DEFAULT), nargs=1,
                    help="Minimum disk brightness; darker images are classified as invalid.")


def add_correction_parser(parser: argparse.ArgumentParser) -> None:
    """Dark/flat calibration and derotation/limb-darkening correction options."""
    cor = parser.add_argument_group("correction options")
    cor.add_argument("--dark_frame_file", default=[], nargs="+",
                     help="Path to dark-frame FITS.")
    cor.add_argument("--flat_field_file", default=[], nargs="+",
                     help="Path to flat-field FITS.")
    cor.add_argument("--apply_derotation", action="store_true",
                     help="Rotate fits_image so North points up.")
    cor.add_argument("--apply_ld_correction", action="store_true",
                     help="Remove limb darkening from the selected frame.")
    cor.add_argument("--background_value", default=BACKGROUND_VALUE_DEFAULT, nargs=1,
                     help="Value written to off-disk (sky) pixels. (None = keep background).")
    cor.add_argument("--fill_value", default=FILL_VALUE_DEFAULT, nargs=1,
                     help="Value written to geometric fill pixels")


def add_header_parser(parser: argparse.ArgumentParser) -> None:
    """FITS header override options."""
    hdr = parser.add_argument_group("header options")
    hdr.add_argument("--header_update_json", default=[], nargs="+",
                     help=(
                         "JSON dict or path to .json file for FITS header overrides.\n"
                         "Examples:\n"
                         '  --header_update_json "{OBJECT: SUN}"\n'
                         '  --header_update_json /path/to/overrides.json'
                     ))


def add_fits_parser(parser: argparse.ArgumentParser) -> None:
    """Output FITS file format options."""
    fits_opt = parser.add_argument_group("fits format options")
    fits_opt.add_argument("--save_mode", default="standard", nargs=1,
                          choices=get_args(FitsSaveMode),
                          help="FITS output file arrangement profile.")
    fits_opt.add_argument("--compressed", action="store_true",
                          help="Force compression on output data arrays.")
    fits_opt.add_argument("--use_full_dynamic_range", action="store_true",
                          help="Scale values across maximum possible integer bit depths.")
    fits_opt.add_argument("--target_type", default="int16", nargs=1,
                          choices=get_args(FitsTargetType),
                          help="Output data array primitive matrix type.")


def add_video_parser(parser: argparse.ArgumentParser) -> None:
    """Video encoding options, shared by run_processing.py (swesnet mode) and run_video_maker.py."""
    vid = parser.add_argument_group("video options")
    vid.add_argument("--video_calc_global_scaling", action="store_true",
                     help="Compute global min/max for consistent brightness.")
    vid.add_argument("--video_saturate_percentile", type=float, default=100.0, nargs=1,
                     help="Percentile cap for global max when computing brightness scale "
                          "(0-100). Prevents bright eruptions from darkening the disk. "
                          "Set to 100 to disable clipping.")
    vid.add_argument("--video_fps", type=int, default=VIDEO_FPS_DEFAULT, nargs=1,
                     help="Frames per second.")
    vid.add_argument("--video_frame_step", type=int, default=VIDEO_FRAME_STEP_DEFAULT, nargs=1,
                     help="Use every Nth frame.")
    vid.add_argument("--video_format", default=VIDEO_FORMAT_DEFAULT, nargs=1,
                     choices=get_args(VideoFormat),
                     help="Video container format.")
    vid.add_argument("--video_codec", default=None, nargs=1,
                     help="Override auto-selected codec (e.g., libx264).")


def add_figure_parser(parser: argparse.ArgumentParser) -> None:
    """Preview-figure rendering/encoding options for ``FigureConfig.from_args``."""
    fig = parser.add_argument_group("figure options")
    fig.add_argument("--preview_figsize", type=int, nargs=2,
                     default=list(FIGURE_SIZE_DEFAULT), metavar=("W", "H"),
                     help="Figure size in inches.")
    fig.add_argument("--preview_format", default=FIGURE_FORMAT_DEFAULT, nargs=1,
                     choices=("jpg", "jpeg", "png"),
                     help="Preview fits_image file format.")
    fig.add_argument("--preview_max_dim", type=int, default=MAX_PREVIEW_DIM_DEFAULT, nargs=1,
                     help="Maximum long-edge pixel dimension of the preview fits_image.")
    fig.add_argument("--preview_jpeg_quality", type=int, default=JPEG_QUALITY_DEFAULT, nargs=1,
                     help="JPEG encoding quality (1-100).")
    fig.add_argument("--preview_jpeg_subsampling", type=int, default=JPEG_SUBSAMPLING_DEFAULT, nargs=1,
                     choices=(0, 1, 2),
                     help="JPEG chroma subsampling (0=4:4:4, 1=4:2:2, 2=4:2:0).")
    fig.add_argument("--preview_jpeg_optimize", action="store_true", default=JPEG_OPTIMIZE_DEFAULT,
                     help="Enable JPEG optimize pass (slower encode).")
    fig.add_argument("--preview_jpeg_progressive", action="store_true", default=JPEG_PROGRESSIVE_DEFAULT,
                     help="Write progressive JPEG (slower encode).")
    fig.add_argument("--preview_rotate_image", action="store_true",
                     help="Rotate fits_image so solar north is up .")
    fig.add_argument("--preview_add_guide_lines", action="store_true",
                     help="Overlay a dashed red circle at the solar limb.")
    fig.add_argument("--preview_saturation_level", type=float, default=None, nargs=1,
                     help="Saturation level of the preview image.")
