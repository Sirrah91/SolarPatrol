"""SWESNET Upload."""
from datetime import datetime
from pathlib import Path, PurePosixPath

import paramiko

from src.config.auth import SwesnetCredentials
from src.core.logging import get_logger
from src.paths.parsing import parse_path
from src.solar.models.instrument import Instrument
from src.time.formatting import format_datetime_to_order

logger = get_logger("upload.swesnet")


def _sftp_mkdir_p(sftp: paramiko.SFTPClient, remote_path: PurePosixPath) -> None:
    """
    Recursively create directories on the remote host (``mkdir -p`` equivalent).

    Parameters
    ----------
    sftp : paramiko.SFTPClient
        Open SFTP session.
    remote_path : PurePosixPath
        Absolute remote path to create.

    Raises
    ------
    ValueError
        If *remote_path* is not absolute.
    """
    if not remote_path.is_absolute():
        raise ValueError(f"remote_path must be absolute, got: {remote_path!r}")

    current = PurePosixPath("/")
    for part in remote_path.relative_to("/").parts:
        current /= part
        try:
            sftp.chdir(str(current))
        except (IOError, FileNotFoundError):
            sftp.mkdir(str(current))
            sftp.chdir(str(current))


def upload_image_to_swesnet(
        fits_file: Path | str,
        datetime_obs: datetime,
        instrument: Instrument,
        jpg_file: Path | str | None = None,
) -> None:
    """
    Upload a processed FITS file (and optionally its JPEG preview) to SWESNET.

    The remote directory is::

        {_ARCHIVE_ROOT}/{wl_subdir}{_DIR_SUFFIX}/{YYYY}/{YYYYMMDD}/

    Parameters
    ----------
    fits_file : Path
    datetime_obs : datetime
        Used to build the dated remote directory.
    instrument: Instrument
        Instrument used for the observation.
    jpg_file : Path or None, optional
        ``None`` skips the JPEG upload.

    Raises
    ------
    PermissionError
        SSH connection failed.
    RuntimeError
        Any file transfer failed.
    """
    creds = SwesnetCredentials()

    fits_file = parse_path(fits_file)
    jpg_file = parse_path(jpg_file)

    remote_dir = (
            creds.get_remote_dir(wl_subdir=instrument.wavelength.name.lower())
            / format_datetime_to_order(datetime_obs, order=0, dt_fmt="%Y")
            / format_datetime_to_order(datetime_obs, order=0, dt_fmt="%Y%m%d")
    )

    logger.debug(f"Connecting to {creds.host} as {creds.username}")
    try:
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(creds.host, username=creds.username, password=creds.password)
    except Exception as exc:
        raise PermissionError(f"SSH connection to {creds.host} failed: {exc}") from exc

    logger.debug(f"Connected. Remote directory: {remote_dir}")

    sftp: paramiko.SFTPClient | None = None
    try:
        sftp = ssh.open_sftp()
        _sftp_mkdir_p(sftp, remote_dir)

        uploads: list[tuple[Path, PurePosixPath]] = [
            (fits_file, remote_dir / fits_file.name),
        ]
        if jpg_file is not None:
            uploads.append((jpg_file, remote_dir / jpg_file.name))

        for local, remote in uploads:
            sftp.put(localpath=str(local), remotepath=str(remote))
            logger.info(f"Uploaded {local.name} -> {remote}")

    except Exception as exc:
        raise RuntimeError(f"SFTP transfer failed: {exc}") from exc

    finally:
        if sftp is not None:
            sftp.close()
        ssh.close()
        logger.debug("SFTP session closed.")
