"""Offline ignition monitoring and shutdown policy tests."""

import unittest

from src.power.ignition import (
    IgnitionMonitor,
    IgnitionState,
)


class TestIgnitionMonitor(unittest.TestCase):

    def setUp(self):

        self.monitor = IgnitionMonitor(
            shutdown_delay=3.0,
            max_sample_gap=2.0,
        )

    def test_initial_state(self):

        self.assertEqual(
            self.monitor.state,
            IgnitionState.UNKNOWN,
        )

    def test_ignition_on(self):

        result = self.monitor.update(True, 0.0)

        self.assertEqual(
            result.state,
            IgnitionState.RUNNING,
        )

        self.assertFalse(result.request_shutdown)

    def test_sustained_ignition_on(self):

        for now in range(100):

            result = self.monitor.update(True, now)

            self.assertFalse(
                result.request_shutdown
            )

    def test_ignition_off_starts_countdown(self):

        self.monitor.update(True, 0.0)

        result = self.monitor.update(False, 1.0)

        self.assertEqual(
            result.state,
            IgnitionState.SHUTDOWN_PENDING,
        )

        self.assertEqual(
            result.remaining_seconds,
            3.0,
        )

    def test_shutdown_after_grace_period(self):

        self.monitor.update(True, 0)

        for now in (1, 2, 3):

            result = self.monitor.update(False, now)

            self.assertFalse(
                result.request_shutdown
            )

        result = self.monitor.update(False, 4)

        self.assertTrue(result.request_shutdown)

        self.assertEqual(
            result.state,
            IgnitionState.SHUTDOWN_REQUESTED,
        )

    def test_ignition_restored_cancels_shutdown(self):

        self.monitor.update(True, 0)
        self.monitor.update(False, 1)
        self.monitor.update(False, 2)

        result = self.monitor.update(True, 3)

        self.assertEqual(
            result.state,
            IgnitionState.RUNNING,
        )

        self.assertFalse(result.request_shutdown)

    def test_new_off_event_restarts_countdown(self):

        self.monitor.update(False, 0)
        self.monitor.update(False, 1)
        self.monitor.update(True, 2)

        result = self.monitor.update(False, 3)

        self.assertEqual(
            result.remaining_seconds,
            3.0,
        )

    def test_unknown_signal_does_not_shutdown(self):

        for now in range(100):

            result = self.monitor.update(None, now)

            self.assertFalse(
                result.request_shutdown
            )

        self.assertEqual(
            result.state,
            IgnitionState.UNKNOWN,
        )

    def test_unknown_signal_cancels_countdown(self):

        self.monitor.update(False, 0)
        self.monitor.update(False, 1)

        result = self.monitor.update(None, 2)

        self.assertEqual(
            result.state,
            IgnitionState.UNKNOWN,
        )

        self.assertFalse(result.request_shutdown)

        result = self.monitor.update(False, 3)

        self.assertEqual(
            result.remaining_seconds,
            3.0,
        )

    def test_missing_samples_reset_countdown(self):

        self.monitor.update(False, 0)
        self.monitor.update(False, 1)

        result = self.monitor.update(False, 10)

        self.assertFalse(result.request_shutdown)

        self.assertEqual(
            result.remaining_seconds,
            3.0,
        )

    def test_shutdown_requested_only_once(self):

        for now in (0, 1, 2, 3):

            result = self.monitor.update(False, now)

        self.assertTrue(result.request_shutdown)

        result = self.monitor.update(False, 4)

        self.assertFalse(result.request_shutdown)

        self.assertEqual(
            result.state,
            IgnitionState.SHUTDOWN_REQUESTED,
        )

    def test_shutdown_latches_after_request(self):

        for now in (0, 1, 2, 3):

            self.monitor.update(False, now)

        result = self.monitor.update(True, 4)

        self.assertEqual(
            result.state,
            IgnitionState.SHUTDOWN_REQUESTED,
        )

        self.assertFalse(result.request_shutdown)

    def test_initial_confirmed_off_state(self):

        for now in (0, 1, 2, 3):

            result = self.monitor.update(False, now)

        self.assertTrue(result.request_shutdown)

    def test_invalid_shutdown_delay(self):

        for value in (
            0,
            -1,
            float("nan"),
            float("inf"),
        ):

            with self.subTest(value=value):

                with self.assertRaises(ValueError):

                    IgnitionMonitor(
                        shutdown_delay=value
                    )

    def test_invalid_sample_gap(self):

        with self.assertRaises(ValueError):

            IgnitionMonitor(max_sample_gap=0)

    def test_invalid_ignition_signal(self):

        with self.assertRaises(ValueError):

            self.monitor.update("off", 0)

    def test_backwards_timestamp_rejected(self):

        self.monitor.update(True, 5)

        with self.assertRaises(ValueError):

            self.monitor.update(False, 4)

    def test_nonfinite_timestamp_rejected(self):

        with self.assertRaises(ValueError):

            self.monitor.update(
                False,
                float("nan"),
            )


if __name__ == "__main__":
    unittest.main()
