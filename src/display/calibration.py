"""Vehicle-specific display measurement calibration."""

import os

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class ThrottleCalibration:
    """Normalize the physical throttle travel."""

    closed_raw: int = 30
    open_raw: int = 190

    def __post_init__(self):
        if not (
            isinstance(self.closed_raw, int)
            and isinstance(self.open_raw, int)
            and 0 <= self.closed_raw < self.open_raw <= 255
        ):
            raise ValueError(
                "Throttle calibration requires "
                "0 <= closed_raw < open_raw <= 255"
            )

    @classmethod
    def from_environment(cls):
        """Load fixed vehicle calibration endpoints."""

        return cls(
            closed_raw=int(
                os.getenv(
                    "JEEPOS_THROTTLE_CLOSED_RAW",
                    "30",
                )
            ),
            open_raw=int(
                os.getenv(
                    "JEEPOS_THROTTLE_OPEN_RAW",
                    "190",
                )
            ),
        )

    def normalize(self, value):
        """Convert ECU throttle percentage to physical travel."""

        if value is None:
            return None

        value = float(value)

        if not isfinite(value):
            return None

        raw = value * 255.0 / 100.0

        normalized = (
            (raw - self.closed_raw)
            / (self.open_raw - self.closed_raw)
            * 100.0
        )

        return max(0.0, min(100.0, normalized))

    def display_value(self, name, value, source):
        """Calibrate physical OBD throttle readings only."""

        if (
            name != "throttle_position_pct"
            or source.upper() != "OBD"
        ):
            return value

        return self.normalize(value)
