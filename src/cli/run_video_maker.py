"""Video Maker CLI."""
import sys
from pathlib import Path

# Ensure project root is on sys.path when script is run directly
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from src.config.env import initialize_environment
initialize_environment()

import argparse
import socket
import logging

from typing import get_args

from src.cli.parsers import add_video_parser, add_optional_parser
from src.cli.models import CustomArgumentParser, CustomFormatter, inplace_process_nargs1_args, farewell
from src.cli.utils import expand_globs
from src.core.logging import setup_logger
from src.grouping.models import FileTime
from src.grouping.filters import filter_valid_file_times, filter_file_times_by_time, file_time_paths
from src.paths.output import OutputFile
from src.paths.parsing import parse_path
from src.time.extraction import get_observation_times
from src.time.formatting import format_datetime_to_order
from src.time.parsing import parse_datetime
from src.config.video import VideoConfig
from src.visual.video import create_video
from src.registry.instruments import get_instrument, InstrumentKey


def _build_parser() -> CustomArgumentParser:
    parser = CustomArgumentParser(
        allow_abbrev=False,
        add_help=False,
        description=(
            "Make a video from processed FITS files.\n\n"
            "Example:\n"
            "  python run_video_maker.py "
            "--fits_names /path/to/fits/*.fits "
            "--output_dir /path/for/video"
        ),
        formatter_class=CustomFormatter,
    )

    req = parser.add_argument_group("required arguments")
    req.add_argument("--fits_names", required=True, nargs="+",
                     help="Paths to FITS files to animate.")
    req.add_argument("--output_dir", required=True, nargs="+",
                     help="Directory to save processed FITS files.")
    req.add_argument("--instrument_key", required=True, nargs=1,
                     choices=get_args(InstrumentKey),
                     help="Instrument used to acquire the observations.")

    basic = parser.add_argument_group("basic options")
    basic.add_argument("--from_time", default=[], nargs="+",
                       help="Start time for data selection (ISO format).")
    basic.add_argument("--to_time", default=[], nargs="+",
                       help="End time for data selection (ISO format).")

    add_video_parser(parser)
    add_optional_parser(parser)

    return parser


def _post_process_args(args: argparse.Namespace) -> None:
    args.output_dir = parse_path(" ".join(args.output_dir))
    args.from_time    = parse_datetime(" ".join(args.from_time) or None)
    args.to_time      = parse_datetime(" ".join(args.to_time) or None)


def main():
    print(f"Running on: {socket.gethostname()}\n", flush=True)

    parser = _build_parser()
    args = parser.parse_args()
    inplace_process_nargs1_args(parser=parser, args=args)
    _post_process_args(args)

    # -----------------------------------------------------------------------
    # Dynamic Debug Logging Activation
    # -----------------------------------------------------------------------
    log_level = logging.DEBUG if args.debug else logging.INFO

    # This automatically updates the centralized "solar_patrol" logger
    # and all its children across the entire pipeline.
    setup_logger(name="solar_patrol", level=log_level)

    all_files = expand_globs(args.fits_names)
    raw_times = get_observation_times(all_files, use_fast_algorithms=True)
    file_times = FileTime.from_lists(all_files, raw_times)

    if args.from_time or args.to_time:
        file_times = filter_file_times_by_time(file_times, args.from_time, args.to_time)

    file_times = filter_valid_file_times(file_times)

    if not file_times:
        print("No files remain after time filtering.", flush=True)
        sys.exit(1)

    files = file_time_paths(file_times)

    first_dt  = file_times[0].time
    date_str = format_datetime_to_order(first_dt, order=0, dt_fmt="%Y%m%d")

    instrument = get_instrument(args.instrument_key)

    fmt        = args.video_format
    video_stem = f"{instrument.code}_l0_{date_str}"
    video_out  = OutputFile(path=args.output_dir / f"{video_stem}.{fmt}", group="patrola", file_mode=0o664)

    config = VideoConfig.from_args(args)
    print(config.pretty())

    result = create_video(filenames=files, output_file=video_out, config=config)

    print(f"\nVideo saved: {result}", flush=True)
    farewell()


if __name__ == "__main__":
    main()
