"""Main Processing CLI."""
import sys
from pathlib import Path

# Ensure project root is on sys.path when script is run directly
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from src.config.env import initialize_environment
# assumes --mode=event is default
_swesnet = any(a in ("swesnet", "--mode=swesnet") for a in sys.argv)
initialize_environment(headless=not _swesnet)

import argparse
import json
import os
import logging
import socket
from math import ceil
from typing import get_args

from src.cli.parsers import (
    add_basic_parser,
    add_disk_parser,
    add_event_parser,
    add_cloud_parser,
    add_correction_parser,
    add_header_parser,
    add_fits_parser,
    add_video_parser,
    add_figure_parser,
    add_optional_parser
)
from src.cli.models import CustomArgumentParser, CustomFormatter, inplace_process_nargs1_args, farewell
from src.clouds.constants import (
    CLOUDS_THRESHOLD_DEFAULT,
)
from src.config.solar_patrol import SolarPatrolConfig
from src.core.constants import (
    OUTPUT_FOV_FACTOR_EVENT,
    OUTPUT_FOV_FACTOR_SWESNET
)
from src.core.logging import setup_logger
from src.core.parsing import strnone_to_none
from src.core.typing import as_typed_tuple
from src.core.types import Bounds
from src.geometry.sizing import compute_max_target_shape
from src.io.headers.readers import get_shape
from src.paths.parsing import parse_path
from src.pipeline.patrol import run_solar_patrol
from src.solar.models.descriptor import ObservationSetup
from src.registry.instruments import get_instrument, InstrumentKey
from src.registry.observatories import get_observatory, ObservatoryKey
from src.time.parsing import parse_datetime


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_bounds(
        value,
        auto_ha: Bounds,
        auto_wl: Bounds,
        is_ha: bool,
) -> Bounds:
    """
    Resolve an ``"auto"`` sentinel or an explicit ``[lo, hi]`` pair to a
    :class:`~src.core.types.Bounds` object.

    When *value* is ``"auto"`` the wavelength-appropriate default is returned.
    Otherwise *value* is treated as an iterable of two floats.
    """
    if value == "auto":
        return auto_ha if is_ha else auto_wl
    return Bounds.from_pair(float(x) for x in value)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _build_parser() -> CustomArgumentParser:
    parser = CustomArgumentParser(
        allow_abbrev=False,
        add_help=False,
        description=(
            "Process data from Solar Patrol at ASU CAS.\n\n"
            "Example:\n"
            "  python run_processing.py "
            "--data_dir /path/to/raw/fits "
            "--output_dir /path/where/to/save/fits "
            "--use_fast_algorithms"
        ),
        formatter_class=CustomFormatter,
    )

    req = parser.add_argument_group("required arguments")
    req.add_argument("--data_dir", required=True, nargs="+",
                     help="Directory containing input FITS files.")
    req.add_argument("--output_dir", required=True, nargs="+",
                     help="Directory to save processed FITS files.")
    req.add_argument("--observatory_key", required=True, nargs=1,
                     choices=get_args(ObservatoryKey),
                     help="Observatory where the observations were acquired.")
    req.add_argument("--instrument_key", required=True, nargs=1,
                     choices=get_args(InstrumentKey),
                     help="Instrument used to acquire the observations.")

    add_basic_parser(parser)
    add_disk_parser(parser)
    add_event_parser(parser)
    add_cloud_parser(parser)
    add_correction_parser(parser)
    add_header_parser(parser)
    add_fits_parser(parser)
    add_video_parser(parser)
    add_figure_parser(parser)
    add_optional_parser(parser)

    return parser


# ---------------------------------------------------------------------------
# Post-processing
# ---------------------------------------------------------------------------

def _post_process_args(args: argparse.Namespace) -> None:
    """Join space-split paths, resolve 'auto' defaults, parse numerics."""
    args.data_dir = parse_path(" ".join(args.data_dir))
    args.output_dir = parse_path(" ".join(args.output_dir))

    args.hek_table_file = parse_path(" ".join(args.hek_table_file) or None)
    args.dark_frame_file = parse_path(" ".join(args.dark_frame_file) or None)
    args.flat_field_file = parse_path(" ".join(args.flat_field_file) or None)

    args.header_update_json = " ".join(args.header_update_json)

    args.from_time = parse_datetime(" ".join(args.from_time) or None)
    args.to_time = parse_datetime(" ".join(args.to_time) or None)

    args.preview_figsize = as_typed_tuple(args.preview_figsize, int, n=2)

    args.max_input_frames = strnone_to_none(args.max_input_frames)
    if args.max_input_frames is not None:
        args.max_input_frames = int(args.max_input_frames)

    args.background_value = strnone_to_none(args.background_value)
    if args.background_value is not None:
        args.background_value = float(args.background_value)

    args.min_flare_class = args.min_flare_class or None
    args.event_types = tuple(set(args.event_types))

    args.observation = ObservationSetup(
        instrument=get_instrument(args.instrument_key),
        observatory=get_observatory(args.observatory_key),
    )

    is_ev = args.mode == "event"

    # Target shape
    if len(args.target_shape) == 1:
        value = args.target_shape[0]
        if value not in ("auto", "max"):
            raise ValueError(
                f"--target_shape: single value must be 'auto' or 'max', got {value!r}"
            )
        args.target_shape = value
    elif len(args.target_shape) == 2:
        try:
            args.target_shape = tuple(int(x) for x in args.target_shape)
        except ValueError:
            raise ValueError(
                f"--target_shape: two-value form must be integers, got {args.target_shape}"
            )
    else:
        raise ValueError(
            f"--target_shape: expected 1 value ('auto'/'max') or 2 values (rows cols), "
            f"got {len(args.target_shape)}: {args.target_shape}"
        )

    if args.target_shape == "auto":
        from src.solar.geometry import solar_fov_pixels

        fov_factor = (
            OUTPUT_FOV_FACTOR_EVENT
            if is_ev
            else OUTPUT_FOV_FACTOR_SWESNET
        )

        size = ceil(
            solar_fov_pixels(
                arcsec_per_pixel=args.observation.instrument.pixel_scale_arcsec,
                radius_factor=fov_factor,
            )
        )

        args.target_shape = (size, size)
    elif args.target_shape == "max":
        from astropy.io import fits
        from src.solar.geometry import reference_solar_radius_px
        from src.io.discovery.fits import find_fits_files

        first_file = find_fits_files(args.data_dir)[0]
        header = fits.getheader(first_file, ext=-1)
        rsun_ref_px = reference_solar_radius_px(
            arcsec_per_pixel=args.observation.instrument.pixel_scale_arcsec,
        )

        args.target_shape = compute_max_target_shape(
            original_shape=get_shape(header),
            radius_px=rsun_ref_px,
            margin_px=5,
            square=True,
        )

    # Workers
    args.max_workers = int(args.max_workers)

    # Cloud threshold
    if args.clouds_threshold == "auto":
        args.clouds_threshold = CLOUDS_THRESHOLD_DEFAULT if is_ev else float("inf")
    else:
        args.clouds_threshold = float(args.clouds_threshold)

    # Remaining numerics
    args.fill_value = float(args.fill_value)
    args.max_factor = float(args.max_factor)
    args.otsu_factor = float(args.otsu_factor)
    args.prominence_threshold = float(args.prominence_threshold)
    args.max_dark = float(args.max_dark)

    # Cadence
    if args.dt_sec_all == "auto":
        args.dt_sec_all = None if is_ev else float("inf")

    for attr in (
            "dt_sec_all", "dt_sec_quiet",
            "dt_sec_precursor", "dt_sec_impulsive", "dt_sec_decay", "dt_sec_post_decay",
            "duration_before_event_sec", "duration_after_event_sec",
            "dt_sec_precursor_other", "dt_sec_other", "dt_sec_post_decay_other",
            "duration_before_other_event_sec", "duration_after_other_event_sec",
    ):
        if getattr(args, attr) is not None:
            setattr(args, attr, float(getattr(args, attr)))

    # Mode-specific overrides
    if is_ev:
        args.upload_to_swesnet = False
    if not is_ev:
        args.delete_raw_data = False

    if args.upload_to_swesnet:
        # Instantiating and touching the property forces the prompt right now
        from src.config.auth import SwesnetCredentials
        _ = SwesnetCredentials().password

    # Header JSON
    if args.header_update_json:
        s = args.header_update_json.strip()

        if os.path.isfile(s):
            with open(s) as f:
                args.header_update_json = json.load(f)
        else:
            args.header_update_json = json.loads(s)

    else:
        args.header_update_json = None


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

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

    config = SolarPatrolConfig.from_args(args)
    print(config.pretty())

    result = run_solar_patrol(config)

    # -----------------------------------------------------------------------
    # Output Handling via File (Method 2)
    # -----------------------------------------------------------------------
    json_data = result.to_json(indent=None)
    output_file = os.getenv("PYTHON_OUTPUT_FILE")

    if output_file:
        # Write to the file PowerShell is waiting for
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(json_data)

    farewell()


if __name__ == "__main__":
    main()
