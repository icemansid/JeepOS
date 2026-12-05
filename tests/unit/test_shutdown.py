"""Tests for centralized application shutdown."""

import signal
import unittest

from threading import Thread
from unittest.mock import patch

from src.shutdown import ShutdownController


class TestShutdownController(unittest.TestCase):

    def setUp(self):
        self.controller = ShutdownController()

    def test_initial_state(self):
        self.assertFalse(self.controller.is_requested())
        self.assertIsNone(self.controller.received_signal)

    def test_request_shutdown(self):
        self.controller.request()
        self.assertTrue(self.controller.is_requested())

    def test_repeated_shutdown_requests(self):
        self.controller.request()
        self.controller.request()
        self.assertTrue(self.controller.is_requested())

    def test_wait_timeout(self):
        self.assertFalse(self.controller.wait(0.01))

    def test_wait_after_shutdown(self):
        self.controller.request()
        self.assertTrue(self.controller.wait(0))

    def test_wait_interrupted_by_shutdown(self):
        results = []

        worker = Thread(
            target=lambda: results.append(
                self.controller.wait(2)
            )
        )

        worker.start()
        self.controller.request()
        worker.join(timeout=3)

        self.assertFalse(worker.is_alive())
        self.assertEqual(results, [True])

    def test_sigterm_requests_shutdown(self):
        self.controller._handle_signal(
            signal.SIGTERM,
            None,
        )

        self.assertTrue(self.controller.is_requested())
        self.assertEqual(
            self.controller.received_signal,
            signal.SIGTERM,
        )

    def test_sigint_requests_shutdown(self):
        self.controller._handle_signal(
            signal.SIGINT,
            None,
        )

        self.assertTrue(self.controller.is_requested())
        self.assertEqual(
            self.controller.received_signal,
            signal.SIGINT,
        )

    def test_first_signal_is_preserved(self):
        self.controller._handle_signal(
            signal.SIGTERM,
            None,
        )

        self.controller._handle_signal(
            signal.SIGINT,
            None,
        )

        self.assertEqual(
            self.controller.received_signal,
            signal.SIGTERM,
        )

    def test_install_and_restore(self):
        original_int = signal.getsignal(signal.SIGINT)
        original_term = signal.getsignal(signal.SIGTERM)

        try:
            self.controller.install()

            self.assertEqual(
                signal.getsignal(signal.SIGINT),
                self.controller._handle_signal,
            )

            self.assertEqual(
                signal.getsignal(signal.SIGTERM),
                self.controller._handle_signal,
            )

        finally:
            self.controller.restore()

        self.assertEqual(
            signal.getsignal(signal.SIGINT),
            original_int,
        )

        self.assertEqual(
            signal.getsignal(signal.SIGTERM),
            original_term,
        )

    def test_repeated_install(self):
        with patch(
            "src.shutdown.signal.signal"
        ) as register:

            self.controller.install()
            self.controller.install()

            self.assertEqual(register.call_count, 2)

            self.controller.restore()

            self.assertEqual(register.call_count, 4)

    def test_restore_without_install(self):
        with patch(
            "src.shutdown.signal.signal"
        ) as register:

            self.controller.restore()
            register.assert_not_called()

    def test_context_manager(self):
        original = signal.getsignal(signal.SIGTERM)

        with self.controller as controller:
            self.assertIs(controller, self.controller)

            self.assertEqual(
                signal.getsignal(signal.SIGTERM),
                self.controller._handle_signal,
            )

        self.assertEqual(
            signal.getsignal(signal.SIGTERM),
            original,
        )

    def test_context_restores_after_exception(self):
        original = signal.getsignal(signal.SIGTERM)

        with self.assertRaises(RuntimeError):
            with self.controller:
                raise RuntimeError("Test exception")

        self.assertEqual(
            signal.getsignal(signal.SIGTERM),
            original,
        )

    def test_partial_install_failure(self):
        with patch(
            "src.shutdown.signal.signal",
            side_effect=[
                signal.SIG_DFL,
                RuntimeError("Installation failed"),
                None,
            ],
        ) as register:

            with self.assertRaises(RuntimeError):
                self.controller.install()

            self.assertEqual(register.call_count, 3)
            self.assertEqual(
                self.controller._previous_handlers,
                {},
            )


if __name__ == "__main__":
    unittest.main()
