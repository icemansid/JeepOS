import unittest

from unittest.mock import patch

from src.obd.health import (
    ConnectionHealth,
    ConnectionState,
    HealthConfig,
)


class TestConnectionHealth(unittest.TestCase):

    def setUp(self):
        self.clock = patch(
            "src.obd.health.time.monotonic"
        ).start()

        self.addCleanup(patch.stopall)

        self.clock.return_value = 100.0

        self.health = ConnectionHealth()

    def test_initial_state(self):
        self.assertEqual(
            self.health.state(),
            ConnectionState.CONNECTING,
        )

    def test_successful_response(self):
        self.health.record_success()

        self.assertEqual(
            self.health.state(),
            ConnectionState.CONNECTED,
        )

    def test_single_failure(self):
        self.health.record_success()
        self.health.record_failure()

        self.assertEqual(
            self.health.state(),
            ConnectionState.CONNECTED,
        )

    def test_degraded_failures(self):
        self.health.record_success()

        for _ in range(3):
            self.health.record_failure()

        self.assertEqual(
            self.health.state(),
            ConnectionState.DEGRADED,
        )

    def test_disconnected_failures(self):
        self.health.record_success()

        for _ in range(10):
            self.health.record_failure()

        self.assertEqual(
            self.health.state(),
            ConnectionState.DISCONNECTED,
        )

        self.assertTrue(
            self.health.needs_reconnect()
        )

    def test_degraded_timeout(self):
        self.health.record_success()
        self.clock.return_value = 102.1

        self.assertEqual(
            self.health.state(),
            ConnectionState.DEGRADED,
        )

    def test_disconnected_timeout(self):
        self.health.record_success()
        self.clock.return_value = 105.1

        self.assertEqual(
            self.health.state(),
            ConnectionState.DISCONNECTED,
        )

    def test_initial_connection_timeout(self):
        self.clock.return_value = 106.0

        self.assertTrue(
            self.health.needs_reconnect()
        )

    def test_recovery(self):
        self.health.record_success()

        for _ in range(5):
            self.health.record_failure()

        self.health.record_success()

        self.assertEqual(
            self.health.state(),
            ConnectionState.CONNECTED,
        )

        self.assertEqual(
            self.health.statistics()[
                "consecutive_failures"
            ],
            0,
        )

    def test_statistics(self):
        self.health.record_success()
        self.health.record_success()
        self.health.record_failure()

        stats = self.health.statistics()

        self.assertEqual(
            stats["successful_requests"], 2
        )

        self.assertEqual(
            stats["failed_requests"], 1
        )

        self.assertAlmostEqual(
            stats["success_rate"],
            66.6666667,
        )

    def test_reset(self):
        self.health.record_success()
        self.health.record_failure()

        self.health.reset()

        stats = self.health.statistics()

        self.assertEqual(
            stats["successful_requests"], 0
        )

        self.assertEqual(
            stats["failed_requests"], 0
        )

        self.assertEqual(
            self.health.state(),
            ConnectionState.CONNECTING,
        )

    def test_custom_thresholds(self):
        health = ConnectionHealth(
            HealthConfig(
                degraded_after=1.0,
                disconnected_after=3.0,
            )
        )

        health.record_success()

        self.clock.return_value = 101.5

        self.assertEqual(
            health.state(),
            ConnectionState.DEGRADED,
        )

        self.clock.return_value = 103.5

        self.assertTrue(
            health.needs_reconnect()
        )


if __name__ == "__main__":
    unittest.main()
