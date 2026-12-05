"""Centralized application shutdown coordination."""

import signal
import time

from threading import Event


class ShutdownController:
    """Coordinate graceful application termination."""

    def __init__(self):
        self._event = Event()
        self._signal = None
        self._previous_handlers = {}

    @property
    def received_signal(self):
        """Return the first received shutdown signal."""
        return self._signal

    def request(self):
        """Request graceful application shutdown."""
        self._event.set()

    def is_requested(self):
        """Return whether shutdown has been requested."""
        return self._signal is not None or self._event.is_set()

    def wait(self, timeout=None):
        """Wait for shutdown or until the timeout expires."""
        deadline = (
            None if timeout is None
            else time.monotonic() + timeout
        )

        while not self.is_requested():
            delay = 0.1

            if deadline is not None:
                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    return self.is_requested()

                delay = min(delay, remaining)

            self._event.wait(delay)

        return True

    def _handle_signal(self, signum, frame):
        """Record the signal and request shutdown."""
        if self._signal is None:
            self._signal = signum

    def install(self):
        """Install application signal handlers."""
        if self._previous_handlers:
            return

        try:
            for signum in (signal.SIGINT, signal.SIGTERM):
                previous = signal.signal(
                    signum,
                    self._handle_signal,
                )

                self._previous_handlers[signum] = previous

        except Exception:
            self.restore()
            raise

    def restore(self):
        """Restore the original process signal handlers."""
        for signum, handler in self._previous_handlers.items():
            signal.signal(signum, handler)

        self._previous_handlers.clear()

    def __enter__(self):
        self.install()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.restore()
