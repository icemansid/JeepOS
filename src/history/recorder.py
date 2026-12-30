"""Independent background historical telemetry recorder."""

import copy
import logging
import math
import time

from datetime import datetime, timezone
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from uuid import uuid4

from src.history.serialization import serialize_telemetry
from src.history.store import (
    CLOCK_QUALITIES,
    HistoryRecord,
    HistoryStore,
)


logger = logging.getLogger(__name__)

AVAILABLE_STATES = {
    "connected",
    "degraded",
}


class HistoricalRecorder:
    """Accept snapshots without blocking on database writes."""

    def __init__(
        self,
        path,
        *,
        source,
        boot_id,
        profile="standard",
        interval=1.0,
        batch_size=5,
        flush_interval=5.0,
        queue_size=120,
        clock_quality=None,
        store_factory=HistoryStore,
    ):

        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("Invalid recording interval")

        if not math.isfinite(flush_interval) or flush_interval <= 0:
            raise ValueError("Invalid flush interval")

        if not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("Invalid batch size")

        if not isinstance(queue_size, int) or queue_size < 1:
            raise ValueError("Invalid queue size")

        if source not in ("obd", "simulator", "mock"):
            raise ValueError("Invalid source")

        if not boot_id:
            raise ValueError("Boot identifier required")

        self.path = path
        self.source = source
        self.boot_id = boot_id
        self.profile = profile
        self.gps_reader = None

        self.session_id = str(uuid4())

        self.interval_ns = max(
            1,
            int(interval * 1000000000),
        )

        self.batch_size = batch_size
        self.flush_interval = flush_interval

        self.clock_quality = (
            clock_quality
            if clock_quality is not None
            else lambda: "unverified"
        )

        self.store_factory = store_factory

        self._queue = Queue(maxsize=queue_size)

        self._stop = Event()
        self._lock = Lock()

        self._thread = None
        self._last_available = None
        self._last_sample_ns = None

        self._accepted = 0
        self._written = 0
        self._dropped = 0
        self._failed = 0
        self._worker_failed = False

    def start(self):

        with self._lock:

            if self._thread is not None:
                return False

            if self._stop.is_set():
                return False

            self._thread = Thread(
                target=self._run,
                name="jeepos-history",
                daemon=True,
            )

            self._thread.start()

            return True

    def is_running(self):

        return (
            self._thread is not None
            and self._thread.is_alive()
            and not self._stop.is_set()
        )

    def offer(
        self,
        telemetry,
        connection_state,
        *,
        observed_at=None,
        monotonic_ns=None,
    ):
        """Offer a snapshot without performing database I/O."""

        if hasattr(connection_state, "value"):

            connection_state = connection_state.value

        if observed_at is None:

            observed_at = datetime.now(timezone.utc)

        if monotonic_ns is None:

            monotonic_ns = time.monotonic_ns()

        available = (
            connection_state in AVAILABLE_STATES
        )

        with self._lock:

            if not self.is_running():
                return False

            changed = (
                available != self._last_available
            )

            if not available and not changed:
                return False

            if (
                available
                and not changed
                and self._last_sample_ns is not None
                and monotonic_ns - self._last_sample_ns
                    < self.interval_ns
            ):
                return False

            kind = (
                "telemetry"
                if available
                else "connection_event"
            )

            try:

                try:
                    quality = self.clock_quality()
                except Exception:
                    logger.warning(
                        "Clock quality unavailable",
                        exc_info=True,
                    )
                    quality = "unverified"

                if quality not in CLOCK_QUALITIES:
                    quality = "unverified"

                gps = {}
                if available and self.source == "obd" and self.gps_reader is not None:
                    from src.gps.history import gps_readings

                    gps = gps_readings(self.gps_reader, monotonic_ns)

                item = (
                    copy.deepcopy(telemetry),
                    connection_state,
                    observed_at,
                    monotonic_ns,
                    kind,
                    quality,
                    gps,
                )

                self._queue.put_nowait(item)

            except Full:

                self._dropped += 1
                return False

            except Exception:

                self._dropped += 1

                logger.exception(
                    "Unable to queue historical snapshot"
                )

                return False

            self._last_available = available
            self._last_sample_ns = monotonic_ns
            self._accepted += 1

            return True

    def _build_record(self, item):

        (
            telemetry,
            connection_state,
            observed_at,
            monotonic_ns,
            kind,
            quality,
            gps,
        ) = item

        payload = serialize_telemetry(
            telemetry,
            source=self.source,
            connection_state=connection_state,
            observed_at=observed_at,
            profile=self.profile,
        )

        payload["record_kind"] = kind
        if gps:
            payload["sensors"].update(gps)

        return HistoryRecord(
            session_id=self.session_id,
            boot_id=self.boot_id,
            observed_at=observed_at,
            monotonic_ns=monotonic_ns,
            clock_quality=quality,
            source=self.source,
            connection_state=connection_state,
            payload=payload,
        )

    def _flush(self, store, batch):

        if not batch:
            return

        for attempt in range(3):

            try:

                count = store.append_many(batch)

                with self._lock:
                    self._written += count

                batch.clear()

                return

            except Exception:

                if attempt == 2:
                    raise

                logger.warning(
                    "Historical database write retry %s",
                    attempt + 1,
                )

                self._stop.wait(0.25)

    def _run(self):

        batch = []
        flush_deadline = None

        try:

            with self.store_factory(self.path) as store:

                while (
                    not self._stop.is_set()
                    or not self._queue.empty()
                ):

                    try:

                        item = self._queue.get(
                            timeout=0.1
                        )

                    except Empty:

                        item = None

                    if item is not None:

                        try:

                            record = self._build_record(
                                item
                            )

                            batch.append(record)

                            if flush_deadline is None:

                                flush_deadline = (
                                    time.monotonic()
                                    + self.flush_interval
                                )

                        except Exception:

                            with self._lock:

                                self._failed += 1

                            logger.exception(
                                "Historical serialization failed"
                            )

                    if batch and (
                        len(batch) >= self.batch_size
                        or time.monotonic() >= flush_deadline
                    ):

                        self._flush(store, batch)

                        flush_deadline = None

                self._flush(store, batch)

        except Exception:

            with self._lock:

                self._worker_failed = True
                self._stop.set()

                self._failed = max(
                    self._failed,
                    self._accepted - self._written,
                )

            logger.exception(
                "Historical recorder worker failed"
            )

    def stop(self, timeout=10.0):
        """Stop accepting snapshots and flush queued records."""

        with self._lock:

            self._stop.set()
            thread = self._thread

        if thread is None:
            return True

        thread.join(timeout)

        return (
            not thread.is_alive()
            and not self._worker_failed
        )

    def statistics(self):

        with self._lock:

            return {
                "accepted": self._accepted,
                "written": self._written,
                "dropped": self._dropped,
                "failed": self._failed,
                "queued": self._queue.qsize(),
                "worker_failed": self._worker_failed,
                "session_id": self.session_id,
            }
