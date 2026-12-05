"""Connection supervisor shutdown regression tests."""

import unittest

from threading import Event
from unittest.mock import MagicMock

from src.obd.health import ConnectionState
from src.obd.supervisor import ConnectionSupervisor


class TestSupervisorShutdown(unittest.TestCase):

    def setUp(self):
        self.vehicle = MagicMock()
        self.vehicle.connect_adapter.return_value = True
        self.vehicle.is_connected.return_value = True
        self.vehicle.is_adapter_connected.return_value = True
        self.vehicle.enter_adapter_only_mode.return_value = False
        self.vehicle.poller.is_running.return_value = True
        self.vehicle.health.state.return_value = (
            ConnectionState.CONNECTED
        )

    def create_supervisor(self, timeout=1.0):
        return ConnectionSupervisor(
            self.vehicle,
            reconnect_interval=0.05,
            monitor_interval=0.01,
            shutdown_timeout=timeout,
        )

    def test_default_shutdown_timeout(self):
        supervisor = ConnectionSupervisor(self.vehicle)

        self.assertEqual(
            supervisor.shutdown_timeout,
            30.0,
        )

    def test_custom_shutdown_timeout(self):
        supervisor = self.create_supervisor(70.0)

        self.assertEqual(
            supervisor.shutdown_timeout,
            70.0,
        )

    def test_invalid_shutdown_timeout(self):
        for timeout in (0, -1, float("inf"), float("nan")):
            with self.subTest(timeout=timeout):
                with self.assertRaises(ValueError):
                    self.create_supervisor(timeout)

    def test_disconnect_without_start(self):
        supervisor = self.create_supervisor()

        supervisor.disconnect()

        self.assertFalse(supervisor.is_running())
        self.vehicle.disconnect.assert_not_called()

    def test_successful_shutdown(self):
        supervisor = self.create_supervisor()

        try:
            self.assertTrue(supervisor.connect())
        finally:
            supervisor.disconnect()

        self.assertFalse(supervisor.is_running())

        self.assertEqual(
            supervisor.state(),
            ConnectionState.DISCONNECTED,
        )

        self.vehicle.disconnect.assert_called()

    def test_cleanup_failure_propagates(self):
        supervisor = self.create_supervisor()
        error = OSError("Serial cleanup failed")

        self.vehicle.disconnect.side_effect = error

        with self.assertLogs(
            "src.obd.supervisor",
            level="ERROR",
        ):
            supervisor.connect()

            with self.assertRaisesRegex(
                RuntimeError,
                "Vehicle cleanup failed",
            ) as result:
                supervisor.disconnect()

        self.assertIs(result.exception.__cause__, error)
        self.assertFalse(supervisor.is_running())

        self.assertEqual(
            supervisor.state(),
            ConnectionState.DISCONNECTED,
        )

    def test_restart_blocked_after_cleanup_failure(self):
        supervisor = self.create_supervisor()

        self.vehicle.disconnect.side_effect = (
            OSError("Serial cleanup failed")
        )

        with self.assertLogs(
            "src.obd.supervisor",
            level="ERROR",
        ):
            supervisor.connect()

            with self.assertRaises(RuntimeError):
                supervisor.disconnect()

        attempts = self.vehicle.connect_adapter.call_count

        with self.assertRaisesRegex(
            RuntimeError,
            "Previous vehicle cleanup failed",
        ):
            supervisor.connect()

        self.assertEqual(
            self.vehicle.connect_adapter.call_count,
            attempts,
        )

        self.assertFalse(supervisor.is_running())

    def test_shutdown_timeout_and_recovery(self):
        entered = Event()
        release = Event()

        def blocked_connection():
            entered.set()
            release.wait(5)
            return False

        self.vehicle.connect_adapter.side_effect = (
            blocked_connection
        )

        supervisor = self.create_supervisor(0.05)

        try:
            supervisor.connect()
            self.assertTrue(entered.wait(2))

            with self.assertRaisesRegex(
                RuntimeError,
                "Connection supervisor shutdown timed out",
            ):
                supervisor.disconnect()

            self.assertTrue(supervisor.is_running())

            self.assertFalse(supervisor.connect())

        finally:
            release.set()
            supervisor.shutdown_timeout = 2.0
            supervisor.disconnect()

        self.assertFalse(supervisor.is_running())

        self.assertEqual(
            supervisor.state(),
            ConnectionState.DISCONNECTED,
        )

        self.vehicle.disconnect.assert_called()


if __name__ == "__main__":
    unittest.main()
