"""Representative Image Selection CLI."""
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

from src.cli.parsers import add_optional_parser
from src.cli.utils import (
    wait_for_exit,
)
from src.cli.models import CustomArgumentParser, CustomFormatter, inplace_process_nargs1_args, farewell
from src.clouds.constants import CLOUDS_THRESHOLD_DEFAULT
from src.config.representative_images import RepresentativeImagesConfig
from src.core.constants import PARTS_DEFAULT, MAX_WORKERS_DEFAULT
from src.core.logging import setup_logger
from src.grouping.buckets import BucketStrategy
from src.paths.parsing import parse_path
from src.pipeline.representative_images import run_representative_image_selection
from src.time.parsing import parse_datetime


def _build_parser() -> CustomArgumentParser:
    parser = CustomArgumentParser(
        allow_abbrev=False,
        add_help=False,
        description=(
            "Select representative (least-cloudy) images across equal time "
            "segments and copy them to an output directory.\n\n"
            "Example:\n"
            "  python run_representative_images.py "
            "--data_dir /path/to/fits "
            "--output_dir /path/for/representatives "
            "--parts 8"
        ),
        formatter_class=CustomFormatter,
    )

    req = parser.add_argument_group("required arguments")
    req.add_argument("--data_dir", required=True, nargs="+",
                     help="Directory containing input FITS files.")
    req.add_argument("--output_dir", required=True, nargs="+",
                     help="Directory to save processed FITS files.")

    basic = parser.add_argument_group("basic options")
    basic.add_argument("--parts", type=int, default=PARTS_DEFAULT, nargs=1,
                       help="Number of equal-duration time segments to select from.")
    basic.add_argument("--bucket_strategy", default="time", nargs=1,
                       choices=[s.value for s in BucketStrategy],
                       help="Strategy for splitting the observation window into buckets.")
    basic.add_argument("--from_time", default=[], nargs="+",
                       help="Start time for data selection (ISO format).")
    basic.add_argument("--to_time", default=[], nargs="+",
                       help="End time for data selection (ISO format).")
    basic.add_argument("--use_fast_algorithms", action="store_true",
                       help="Use faster but less precise algorithms.")
    basic.add_argument("--max_workers", default=str(MAX_WORKERS_DEFAULT), nargs=1,
                       help="Parallel workers for fits_image scoring.")
    basic.add_argument("--clouds_threshold", default=CLOUDS_THRESHOLD_DEFAULT, nargs=1,
                       help="Maximum accepted cloud score.")

    add_optional_parser(parser)

    return parser


def _post_process_args(args: argparse.Namespace) -> None:
    args.data_dir = parse_path(" ".join(args.data_dir))
    args.output_dir = parse_path(" ".join(args.output_dir))

    args.from_time = parse_datetime(" ".join(args.from_time) or None)
    args.to_time = parse_datetime(" ".join(args.to_time) or None)

    args.max_workers = int(args.max_workers)
    args.clouds_threshold = float(args.clouds_threshold)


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

    config = RepresentativeImagesConfig.from_args(args)
    print(config.pretty())

    selected = run_representative_image_selection(config)

    if not selected:
        print("No representative images were selected. Increase '--clouds_threshold'.", flush=True)
        return

    print(f"\n{len(selected)} representative images saved to: {config.output.output_dir}", flush=True)
    farewell()


if __name__ == "__main__":
    main()
    wait_for_exit("Hotovo. Stiskni Enter pro ukonceni.")
