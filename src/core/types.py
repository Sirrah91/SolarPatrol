"""Type Aliases.

Location: src/core/types.py

Central repository of type aliases used in annotations across the codebase.
Import from here rather than re-defining aliases in individual modules.
"""
from datetime import datetime
from typing import Literal, TypeAlias, Iterable, Self, TypeVar

import numpy as np
from src.core.models import Serializable
from src.core.decorators import dataclass_model

# ---------------------------------------------------------------------------
# Array types
# ---------------------------------------------------------------------------
ImageMask: TypeAlias = np.ndarray             # Boolean mask (True = inside solar disk)
RawImageArray: TypeAlias = np.ndarray         # Uncalibrated raw numbers from detector
CalibratedImageArray: TypeAlias = np.ndarray  # Photometrically corrected matrix
ProcessedImageArray: TypeAlias = np.ndarray    # Spatially transformed/aligned final science frame
CalibrationArray: TypeAlias = np.ndarray      # Master calibration frames (e.g. Dark, Flat)
CoordinateGrid: TypeAlias = np.ndarray        # Float coordinate systems (e.g. mu, radius, theta)

AnySolarArray = TypeVar(
    "AnySolarArray",
    RawImageArray,
    CalibratedImageArray,
    ProcessedImageArray,
)
AnyFitsDataArray = TypeVar(
    "AnyFitsDataArray",
    RawImageArray,
    CalibratedImageArray,
    ProcessedImageArray,
    CalibrationArray,
)

# ---------------------------------------------------------------------------
# Misc types
# ---------------------------------------------------------------------------

CoordinateTuple: TypeAlias = tuple[float, float]  # Coordinate Tuple (x, y)

SOLIdList: TypeAlias = list[str]  # collection of SOL IDs

# ---------------------------------------------------------------------------
# String literals
# ---------------------------------------------------------------------------

# Top-level pipeline operating mode.
ProcessingMode: TypeAlias = Literal["event", "swesnet"]

# Event Types (HEK)
EventType: TypeAlias = Literal["FL", "CE", "SS", "AR", "FI", "FE", "FA", "CJ", "ER", "EE", "BU"]

# HEK format
HEKFormat: TypeAlias = Literal["json", "tabbed", "noaa"]

# Observation cadence
CadenceValue: TypeAlias = float | Literal["adaptive", "unknown"]

# Image sharpness metric name.
SharpnessMethod: TypeAlias = Literal["laplacian"]

# Figure Formats
FigureFormat: TypeAlias = Literal["jpg", "pdf"]

# Video Formats
VideoFormat: TypeAlias = Literal["avi", "mp4"]

# FITS write mode: standard (empty primary + fits_image extension) or flat (fits_image in primary HDU).
FitsSaveMode: TypeAlias = Literal["standard", "flat"]

# FITS data formats
FitsTargetType: TypeAlias = Literal["int16", "int32", "float16", "float32"]

# ---------------------------------------------------------------------------
# Domain Lifecycle Containers
# ---------------------------------------------------------------------------


@dataclass_model
class RawFrame(Serializable):
    """Pairs a raw fits_image array directly with its metadata observation time."""
    data: RawImageArray
    time: datetime


@dataclass_model
class CalibratedFrame(Serializable):
    """Pairs a photometrically corrected array with its metadata observation time."""
    data: CalibratedImageArray
    time: datetime


@dataclass_model
class ProcessedFrame(Serializable):
    """Pairs a fully aligned and derotated array with its metadata observation time."""
    data: ProcessedImageArray
    time: datetime


@dataclass_model
class Bounds(Serializable):
    lo: float
    hi: float

    def __contains__(self, x: float) -> bool:
        """Enables:  if x in bounds"""
        return self.lo <= x <= self.hi

    @classmethod
    def from_pair(cls, pair: Self | Iterable[float]) -> Self:
        if isinstance(pair, cls):
            return pair

        lo, hi = pair
        return cls(lo=lo, hi=hi)

    def distance(self, x: float) -> float:
        """Normalised distance outside the interval; 0.0 if inside."""
        if np.isnan(x):
            return 5.0
        if x < self.lo:
            return abs((self.lo - x) / self.lo) if self.lo != 0 else 0.0
        if x > self.hi:
            return abs((x - self.hi) / self.hi) if self.hi != 0 else 0.0
        return 0.0
