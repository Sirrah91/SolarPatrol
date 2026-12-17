"""FITS Viewer CLI."""
import sys
from pathlib import Path

# Ensure project root is on sys.path when script is run directly
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from src.config.env import initialize_environment
initialize_environment(headless=False)  # interactive

import argparse
from os import path
from typing import get_args
import socket
import logging
from scipy.ndimage import center_of_mass

from matplotlib import pyplot as plt

from src.cli.parsers import add_figure_parser, add_optional_parser
from src.cli.models import CustomArgumentParser, CustomFormatter, inplace_process_nargs1_args, print_args
from src.cli.utils import expand_globs
from src.config.figure import FigureConfig
from src.core.logging import setup_logger
from src.core.typing import as_typed_tuple
from src.geometry.models import Circle, ImageGeometry
from src.io.fits import read_fits
from src.io.headers.models import SolarWCS
from src.io.models import FitsImage
from src.solar.calculations.ephemeris import get_solar_ephemeris
from src.solar.models.observer import SolarObserverGeometry
from src.registry.instruments import get_instrument, InstrumentKey
from src.registry.observatories import get_observatory, ObservatoryKey
from src.time.extraction import get_observation_times
from src.visual.solar_map import setup_sunpy_axes


def _estimate_geometry(
    fits_image: FitsImage,
    *,
    pixel_scale_arcsec: float,
) -> ImageGeometry:
    """
    Construct an approximate fits_image geometry for visualization only.

    The geometry is estimated from the fits_image content and should not be
    used for scientific analysis.
    """
    cy, cx = center_of_mass(fits_image.data)

    return ImageGeometry(
        disk=Circle(
            row_center=cy,
            col_center=cx,
            radius=960.0 / pixel_scale_arcsec,
        ),
        target_shape=fits_image.data.shape,
        pixel_scale_arcsec=pixel_scale_arcsec,
    )


def _build_parser() -> CustomArgumentParser:
    parser = CustomArgumentParser(
        allow_abbrev=False,
        add_help=False,
        description=(
            "Display FITS images interactively.\n\n"
            "Example:\n"
            "  python plot_fits.py "
            "--fits_names /path/to/a.fits /path/to/b.fits\n\n"
            "Controls:\n"
            "  [Enter]  next fits_image\n"
            "  q        quit"
        ),
        formatter_class=CustomFormatter,
    )

    req = parser.add_argument_group("required arguments")
    req.add_argument("--fits_names", required=True, nargs="+",
                     help="Paths to FITS files to display.")
    req.add_argument("--observatory_key", required=True, nargs=1,
                     choices=get_args(ObservatoryKey),
                     help="Observatory where the observations were acquired.")
    req.add_argument("--instrument_key", required=True, nargs=1,
                     choices=get_args(InstrumentKey),
                     help="Instrument used to acquire the observations.")

    add_figure_parser(parser)
    add_optional_parser(parser)

    return parser


def _post_process_args(args: argparse.Namespace) -> None:
    args.preview_figsize = as_typed_tuple(args.preview_figsize, int, n=2)


def main():
    print(f"Running on: {socket.gethostname()}\n", flush=True)

    parser = _build_parser()
    args = parser.parse_args()
    inplace_process_nargs1_args(parser=parser, args=args)
    _post_process_args(args)
    print_args(args)

    # -----------------------------------------------------------------------
    # Dynamic Debug Logging Activation
    # -----------------------------------------------------------------------
    log_level = logging.DEBUG if args.debug else logging.INFO

    # This automatically updates the centralized "solar_patrol" logger
    # and all its children across the entire pipeline.
    setup_logger(name="solar_patrol", level=log_level)

    for filename in expand_globs(args.fits_names):
        fits_image = read_fits(filename)

        obstime = get_observation_times([filename], use_fast_algorithms=True)[0]
        fits_image.header.setdefault("DATE-OBS", obstime.isoformat())
        fits_image.header.setdefault("DATE-BEG", obstime.isoformat())

        instrument = get_instrument(args.instrument_key)
        observatory = get_observatory(args.observatory_key)

        geometry = _estimate_geometry(
            fits_image,
            pixel_scale_arcsec=instrument.pixel_scale_arcsec,
        )

        observer = SolarObserverGeometry(
            observatory=observatory,
            obstime=obstime,
        )

        ephemeris = get_solar_ephemeris(obstime)

        SolarWCS(
            geometry=geometry,
            observer=observer,
            ephemeris=ephemeris,
            derotated=False,
        ).apply(fits_image.header)

        fig, ax, _ = setup_sunpy_axes(
            fits_image,
            config=FigureConfig.from_args(args),
            title_suffix=", ".join((instrument.name, observatory.display_name)),
        )

        manager = plt.figure(figsize=fig.get_size_inches()).canvas.manager
        manager.canvas.figure = fig
        fig.set_canvas(manager.canvas)

        plt.show(block=False)
        fig.canvas.draw()
        fig.canvas.flush_events()
        plt.pause(0.2)

        print(
            f"\nViewing: {path.basename(filename)} | "
            "[Enter] next, [q] quit:",
            flush=True,
        )
        user_input = sys.stdin.readline().strip().lower()
        plt.close(fig)

        if user_input == "q":
            break


if __name__ == "__main__":
    main()
