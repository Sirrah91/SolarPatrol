"""Preview Image Generation."""
import astropy.units as u
import matplotlib.patches as patches
from matplotlib import pyplot as plt

from src.config.figure import FigureConfig
from src.core.logging import get_logger
from src.core.types import AnySolarArray
from src.io.models import FitsImage
from src.paths.output import OutputFile
from src.pipeline.timing import PipelineTimer, untimed_section
from src.solar.models.instrument import Instrument
from src.solar.models.observatory import Observatory
from src.visual.solar_map import setup_sunpy_axes

logger = get_logger("visual.preview")


def create_preview_image(
        output_file: OutputFile,
        fits_image: FitsImage[AnySolarArray],
        *,
        config: FigureConfig,
        observatory: Observatory | None = None,
        instrument: Instrument | None = None,
        interactive: bool = False,
        timer: PipelineTimer | None = None,
) -> OutputFile | None | str:
    """
    Create a JPEG preview fits_image from a processed FITS fits_image.

    Parameters
    ----------
    output_file : OutputFile
        Destination path with group and permission settings.
    fits_image : FitsImage
        Source pixel data and FITS header.
    config : FigureConfig
        Figure configuration file.
    instrument : Instrument, optional
        Instrument metadata for display purposes.
    observatory : Observatory, optional
        Observatory metadata for display purposes.
    interactive : bool, optional
        Pause and prompt for save/skip confirmation.

    Returns
    -------
    OutputFile or None or str
        The written file, or ``None`` if the user declined (interactive mode).
        Returns ``"BREAK"`` (str) when the user requests skipping to the next hour.
    """
    parts = []
    if instrument is not None and instrument.wavelength.name:
        parts.append(instrument.wavelength.name)
    if observatory is not None and observatory.display_name:
        parts.append(observatory.display_name)
    title_suffix = ", ".join(parts)

    fig, ax, my_map = setup_sunpy_axes(
        fits_image, config=config, title_suffix=title_suffix,
    )

    if config.add_guide_lines:
        radius = my_map.rsun_obs.to(u.arcsec).value / my_map.scale.axis1.value
        ax.add_patch(patches.Circle(
            (my_map.reference_pixel.x.value, my_map.reference_pixel.y.value),
            radius,
            edgecolor="red", facecolor="none", linestyle="--",
        ))

    if interactive:
        # Interactive debug path needs a real pyplot-managed figure for the
        # GUI event loop, so we re-parent it here rather than complicate the
        # fast non-interactive path in setup_sunpy_axes.
        manager = plt.figure(figsize=config.figsize).canvas.manager
        manager.canvas.figure = fig
        fig.set_canvas(manager.canvas)
        plt.show(block=False)
        fig.canvas.draw()
        fig.canvas.flush_events()

        valid = {"1", "ano", "0", "ne", "break", "konec", "s"}
        action = None

        with untimed_section(timer):
            while action not in valid:
                plt.pause(0.05)
                action = input(
                    "Ulozit obrazek? \n"
                    "\t1 | ano | ANO -> ulozit \n"
                    "\t0 | ne | NE -> neukladat\n"
                    "\tkonec | break | BREAK -> preskoc na dalsi hodinu\n"
                    "\ts -> zmenit cas dalsiho zpracovani\n\n"
                    "Obrazek se nezobrazil spravne? \n"
                    "\tzmackni cokoli jineho\n"
                ).strip().lower()

        if action in ("0", "ne"):
            plt.close(fig)
            return None

        if action in ("break", "konec"):
            plt.close(fig)
            return "BREAK"

        if action in ("s",):
            plt.close(fig)
            return "S"

    output_file.ensure_parent()
    fig.savefig(str(output_file), format=config.figure_format, **config.savefig_kwargs)

    plt.close(fig)
    output_file.secure()

    logger.info(f"Preview saved: {output_file}")

    return output_file
