"""Mask Generation Constants."""

# Masking Defaults
OTSU_FACTOR_DEFAULT: float = 0.9

OTSU_FACTORS_FOR_CENTER_DEFAULT: tuple[float, ...] = (0.8, 0.9, 1.0, 1.1)

# Scaling factor for the 99.5th percentile intensity used to detect the solar disk.
MAX_FACTOR_DEFAULT: float = 0.2

# Signal-above-background threshold for slow radial-median masking.
PROMINENCE_THRESHOLD_DEFAULT: float = 5.0
