# SolarPatrol

**Automated selection and processing of solar observations.**

SolarPatrol is a Python application designed to automatically assess, select, and process existing solar observations based on the observed solar activity.

It analyses observations provided in user-specified data directories, evaluates their scientific usefulness and observational conditions, and identifies the most suitable data for further scientific use. The assessment can take into account various aspects of the observations, including solar activity and atmospheric conditions. Selected observations can optionally undergo additional processing before being saved or transferred to a remote archive.

SolarPatrol is designed to support observations from multiple instruments and observatories through a modular architecture, allowing instrument-specific functionality to be integrated into a common workflow.

## Main features

- **Automated observation selection** – Evaluates available observations and selects the most scientifically useful ones based on solar conditions and configured criteria.
- **Solar activity assessment** – Analyses the observed solar features and activity to identify scientifically relevant observations.
- **Cloud assessment** – Evaluates atmospheric conditions and their potential impact on observation quality.
- **Image processing** – Provides optional processing of selected observations.
- **Multi-instrument support** – Uses a modular architecture to accommodate different instruments and observatories.
- **FITS data management** – Handles astronomical observations in FITS format.
- **Remote data transfer** – Supports uploading selected and processed observations to the SWESNET archive.

## General workflow

1. **Input data** – Specify directories containing existing solar observations.
2. **Assessment** – Evaluate the observations based on solar activity and observational conditions.
3. **Selection** – Identify the most suitable observations according to the configured selection criteria.
4. **Processing (optional)** – Apply additional processing to the selected observations.
5. **Storage** – Save the selected observations and processing results.
6. **Upload (optional)** – Transfer the resulting data to a remote SWESNET archive.

Processing and remote upload are optional, allowing SolarPatrol to be used for observation selection independently of the subsequent data-handling steps.

## Requirements

SolarPatrol is written in Python and relies on scientific Python and solar-physics libraries.

Its dependencies include:

- [Astropy](https://www.astropy.org/)
- [SunPy](https://sunpy.org/)
- [NumPy](https://numpy.org/)
- [SciPy](https://scipy.org/)
- [Pandas](https://pandas.pydata.org/)
- [Matplotlib](https://matplotlib.org/)
- [scikit-image](https://scikit-image.org/)
- [OpenCV](https://opencv.org/)
- [Paramiko](https://www.paramiko.org/)

The complete dependency list is maintained in `requirements.in`, with the resolved dependencies provided in `requirements.txt`.

## Installation

Clone the repository:

```bash
git clone https://github.com/Sirrah91/SolarPatrol.git
cd SolarPatrol
```

Create and activate a virtual environment.

**Linux:**

```bash
python -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

## Usage

SolarPatrol provides command-line entry points located in `src/cli`.

The CLI provides access to the application's observation selection and processing functionality.

The available commands and their arguments are documented through their respective help messages.

For example, to inspect the available command-line options, use the relevant entry point with `--help`.

## Configuration

SolarPatrol supports configurable application settings, including instrument-specific parameters and remote data-transfer credentials.

Configuration can be supplied through the application settings or environment variables, depending on the functionality being used.

### SWESNET upload

Remote upload functionality can be configured through the following environment variables:

| Variable | Description |
|---|---|
| `SWESNET_HOST` | Remote server hostname |
| `SWESNET_USERNAME` | Remote account username |
| `SWESNET_PASSWORD` | Remote account password |
| `SWESNET_ARCHIVE_ROOT` | Root directory of the remote archive |
| `SWESNET_DIR_SUFFIX` | Optional suffix appended to the wavelength directory |

For example, in Linux:

```bash
export SWESNET_HOST="your-server"
export SWESNET_USERNAME="your-username"
export SWESNET_PASSWORD="your-password"
export SWESNET_ARCHIVE_ROOT="/path/to/archive"
export SWESNET_DIR_SUFFIX=""
```

In Windows PowerShell:

```powershell
$env:SWESNET_HOST = "your-server"
$env:SWESNET_USERNAME = "your-username"
$env:SWESNET_PASSWORD = "your-password"
$env:SWESNET_ARCHIVE_ROOT = "/path/to/archive"
$env:SWESNET_DIR_SUFFIX = ""
```

Missing credentials can also be requested interactively when needed.

**Security:** Never commit passwords, access tokens, or other sensitive credentials to the repository.

## License

See [LICENSE](LICENSE) for licensing information.
