# SolarPatrol

**Automated selection and processing of solar observations.**

SolarPatrol is a Python application designed to automatically assess, select, and process solar observations based on the observed solar activity.

Rather than simply selecting observations based on image quality or acquisition time, SolarPatrol considers what is happening on the Sun. It evaluates available observations, identifies the most suitable data, and optionally applies further processing before saving the selected results.

The application is designed to support observations from different solar instruments and observatories through a modular and extensible architecture.

## Main features

- **Automated observation selection** – Evaluates multiple observations and selects the most scientifically useful ones based on solar conditions.
- **Solar activity assessment** – Considers the observed solar structures and their evolution when evaluating observations.
- **Cloud assessment** – Evaluates atmospheric conditions and cloud contamination.
- **Image processing** – Optionally processes selected observations before saving them.
- **Multi-instrument support** – Supports instrument-specific configurations and processing workflows.
- **FITS data management** – Handles astronomical image data and associated metadata.
- **Remote data transfer** – Optionally uploads selected and processed observations to SWESNET through SFTP.

## Workflow

The typical SolarPatrol workflow consists of the following steps:

1. **Observation collection** – Collect observations from the configured instruments.
2. **Assessment** – Evaluate the observations, considering solar activity and observational conditions.
3. **Selection** – Identify the best observations according to the configured selection criteria.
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
