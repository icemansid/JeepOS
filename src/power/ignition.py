"""Hardware-independent ignition shutdown policy.

This module makes decisions only. It does not access GPIO,
execute system commands, or shut down the operating system.
"""

from dataclasses import dataclass
from enum import Enum
from math import isfinite


class IgnitionState(str, Enum):

    UNKNOWN = "unknown"
    RUNNING = "running"
    SHUTDOWN_PENDING = "shutdown_pending"
    SHUTDOWN_REQUESTED = "shutdown_requested"


@dataclass(frozen=True)
class IgnitionDecision:

    state: IgnitionState
    remaining_seconds: float | None = None
    request_shutdown: bool = False


class IgnitionMonitor:
    """Require a continuous confirmed ignition-off interval."""

    def __init__(
        self,
        shutdown_delay=30.0,
        max_sample_gap=2.5,
    ):

        if (
            not isfinite(shutdown_delay)
            or shutdown_delay <= 0
        ):
            raise ValueError(
                "Shutdown delay must be positive and finite"
            )

        if (
            not isfinite(max_sample_gap)
            or max_sample_gap <= 0
        ):
            raise ValueError(
                "Sample gap must be positive and finite"
            )

        self.shutdown_delay = float(shutdown_delay)
        self.max_sample_gap = float(max_sample_gap)

        self.state = IgnitionState.UNKNOWN

        self._off_since = None
        self._last_sample = None

    def update(self, ignition, now):
        """Process True, False, or None using monotonic time."""

        if ignition is not None and type(ignition) is not bool:

            raise ValueError(
                "Ignition must be True, False, or None"
            )

        if not isfinite(now):

            raise ValueError(
                "Timestamp must be finite"
            )

        if (
            self._last_sample is not None
            and now < self._last_sample
        ):

            raise ValueError(
                "Monotonic time cannot move backwards"
            )

        if self.state == IgnitionState.SHUTDOWN_REQUESTED:

            return IgnitionDecision(self.state)

        if (
            self._last_sample is not None
            and now - self._last_sample > self.max_sample_gap
        ):

            # Do not count unobserved time toward shutdown.
            self._off_since = None

        self._last_sample = now

        if ignition is None:

            self._off_since = None
            self.state = IgnitionState.UNKNOWN

            return IgnitionDecision(self.state)

        if ignition is True:

            self._off_since = None
            self.state = IgnitionState.RUNNING

            return IgnitionDecision(self.state)

        if self._off_since is None:

            self._off_since = now

        elapsed = now - self._off_since

        remaining = max(
            0.0,
            self.shutdown_delay - elapsed,
        )

        if remaining <= 0:

            self.state = (
                IgnitionState.SHUTDOWN_REQUESTED
            )

            return IgnitionDecision(
                self.state,
                remaining_seconds=0.0,
                request_shutdown=True,
            )

        self.state = (
            IgnitionState.SHUTDOWN_PENDING
        )

        return IgnitionDecision(
            self.state,
            remaining_seconds=remaining,
        )
