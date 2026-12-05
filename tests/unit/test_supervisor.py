import time
import unittest

from unittest.mock import MagicMock

from src.obd.health import ConnectionState
from src.obd.supervisor import ConnectionSupervisor


class TestConnectionSupervisor(unittest.TestCase):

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

        self.supervisor = ConnectionSupervisor(
            self.vehicle,
            reconnect_interval=0.05,
            monitor_interval=0.01,
        )

        self.addCleanup(self.supervisor.disconnect)

    def wait_until(self, condition, timeout=3.0):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if condition():
                return True

            time.sleep(0.01)

        return condition()

    def test_initial_state(self):
        self.assertEqual(
            self.supervisor.state(),
            ConnectionState.DISCONNECTED,
        )

    def test_start_and_stop(self):
        self.assertTrue(self.supervisor.connect())

        self.assertTrue(
            self.wait_until(
                self.supervisor.is_connected
            )
        )

        self.supervisor.disconnect()

        self.assertFalse(
            self.supervisor.is_running()
        )

        self.assertEqual(
            self.supervisor.state(),
            ConnectionState.DISCONNECTED,
        )

    def test_duplicate_start(self):
        self.supervisor.connect()
        original_thread = self.supervisor._thread

        self.supervisor.connect()

        self.assertIs(
            original_thread,
            self.supervisor._thread,
        )

    def test_initial_connection_failure(self):
        self.vehicle.connect_adapter.return_value = False

        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.connect_adapter.call_count >= 2
            )
        )

        self.assertFalse(
            self.supervisor.is_connected()
        )

    def test_connection_retry(self):
        self.vehicle.connect_adapter.side_effect = [
            False,
            False,
            True,
        ]

        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                self.supervisor.is_connected
            )
        )

        self.assertEqual(
            self.vehicle.connect_adapter.call_count,
            3,
        )

    def test_degraded_connection(self):
        self.vehicle.health.state.return_value = (
            ConnectionState.DEGRADED
        )

        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                lambda: self.supervisor.state()
                == ConnectionState.DEGRADED
            )
        )

        self.assertTrue(
            self.supervisor.is_connected()
        )

    def test_recovery_from_degraded(self):
        self.vehicle.health.state.return_value = (
            ConnectionState.DEGRADED
        )

        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                lambda: self.supervisor.state()
                == ConnectionState.DEGRADED
            )
        )

        self.vehicle.health.state.return_value = (
            ConnectionState.CONNECTED
        )

        self.assertTrue(
            self.wait_until(
                lambda: self.supervisor.state()
                == ConnectionState.CONNECTED
            )
        )

        self.assertEqual(
            self.vehicle.connect_adapter.call_count,
            1,
        )

    def test_lost_ecu_communication(self):
        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                self.supervisor.is_connected
            )
        )

        self.vehicle.health.state.return_value = (
            ConnectionState.DISCONNECTED
        )

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.disconnect.called
            )
        )

        self.vehicle.health.state.return_value = (
            ConnectionState.CONNECTED
        )

        self.assertTrue(
            self.wait_until(
                lambda: (
                    self.vehicle.connect_adapter.call_count >= 2
                    and self.supervisor.is_connected()
                )
            )
        )

    def test_stopped_poller(self):
        self.vehicle.poller.is_running.return_value = False

        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.disconnect.called
            )
        )

    def test_cached_telemetry(self):
        self.assertIs(
            self.supervisor.read(),
            self.vehicle.read.return_value,
        )

    def test_statistics(self):
        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                self.supervisor.is_connected
            )
        )

        stats = self.supervisor.statistics()

        self.assertEqual(
            stats["connection_attempts"], 1
        )

        self.assertEqual(
            stats["successful_connections"], 1
        )

        self.assertEqual(
            stats["connection_losses"], 0
        )

    def test_restart(self):
        self.supervisor.connect()
        self.supervisor.disconnect()

        self.assertTrue(
            self.supervisor.connect()
        )

        self.assertTrue(
            self.wait_until(
                self.supervisor.is_connected
            )
        )


if __name__ == "__main__":
    unittest.main()
