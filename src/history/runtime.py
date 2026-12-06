"""Optional application-level historical recording."""

import logging

from pathlib import Path

from src.history.capacity import CapacityLimitedStore
from src.history.clock import (
    ClockQualityMonitor,
    read_boot_id,
)
from src.history.recorder import HistoricalRecorder


logger = logging.getLogger(__name__)


def default_database_path(source):
    """Separate physical and simulated data by default."""

    if source not in {"obd", "simulator", "mock"}:
        raise ValueError("Unknown historical data source")

    return (
        Path.home()
        / ".local"
        / "state"
        / "jeepos"
        / "history"
        / f"{source}.sqlite3"
    )


class HistoryRuntime:
    """Manage recorder and clock monitor lifecycles."""

    def __init__(self, args):

        self.clock = ClockQualityMonitor()

        path = (
            Path(args.history_db).expanduser()
            if args.history_db
            else default_database_path(args.source)
        )

        self.recorder = HistoricalRecorder(
            path,
            source=args.source,
            boot_id=read_boot_id(),
            profile=args.polling_profile,
            interval=args.history_interval,
            clock_quality=self.clock.quality,
            store_factory=CapacityLimitedStore,
        )

        self._offer_error_reported = False

    def start(self):

        self.clock.start()

        try:
            self.recorder.start()
        except Exception:
            self.clock.stop()
            raise

        logger.info("Historical recording initialized")

    def offer(self, telemetry, state):
        """Accept an existing application snapshot."""

        try:
            self.recorder.offer(
                telemetry,
                getattr(state, "value", state),
            )

        except Exception:

            if not self._offer_error_reported:

                logger.exception(
                    "Historical recording snapshot failed"
                )

                self._offer_error_reported = True

    def stop(self):

        try:

            stopped = self.recorder.stop()

            logger.info(
                "Historical recording stopped: %s",
                self.recorder.statistics(),
            )

            if stopped is False:
                logger.error(
                    "Historical recorder shutdown incomplete"
                )

        finally:
            self.clock.stop()


def start_history(args):
    """Initialize optional recording without disrupting JeepOS."""

    if getattr(args, "history", False) is not True:
        return None

    runtime = None

    try:

        runtime = HistoryRuntime(args)
        runtime.start()

        return runtime

    except Exception:

        logger.exception(
            "Historical recording unavailable"
        )

        if runtime is not None:
            try:
                runtime.stop()
            except Exception:
                logger.exception(
                    "Historical recorder cleanup failed"
                )

        return None
