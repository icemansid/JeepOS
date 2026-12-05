"""Independent adapter and ECU recovery integration tests."""

import io
import time
import unittest

from unittest.mock import MagicMock

from rich.console import Console

from src.display.terminal import TerminalDashboard
from src.obd.cache import TelemetryCache
from src.obd.health import ConnectionState
from src.obd.supervisor import ConnectionSupervisor
from src.obd.vehicle import OBDVehicle


class TestSupervisorRecovery(unittest.TestCase):

    def setUp(self):
        self.vehicle = MagicMock()

        self.vehicle.connect_adapter.return_value = True
        self.vehicle.is_adapter_connected.return_value = True
        self.vehicle.is_connected.return_value = False
        self.vehicle.poller.is_running.return_value = True
        self.vehicle.recover_ecu.return_value = False

        self.vehicle.health.state.return_value = (
            ConnectionState.CONNECTED
        )

        self.supervisor = ConnectionSupervisor(
            self.vehicle,
            reconnect_interval=0.15,
            monitor_interval=0.01,
            shutdown_timeout=3.0,
        )

        self.addCleanup(self.supervisor.disconnect)

    def wait_until(self, condition, timeout=3.0):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if condition():
                return True

            time.sleep(0.01)

        return condition()

    def wait_state(self, state):
        self.assertTrue(
            self.wait_until(
                lambda: self.supervisor.state() == state
            ),
            f"Expected state: {state}",
        )

    def test_adapter_only_startup(self):
        self.supervisor.connect()
        self.wait_state(ConnectionState.ADAPTER_ONLY)

        self.assertFalse(
            self.supervisor.is_connected()
        )

        stats = self.supervisor.statistics()

        self.assertGreaterEqual(
            stats["successful_adapter_connections"], 1
        )

        self.assertEqual(
            stats["successful_connections"], 0
        )

    def test_automatic_ecu_recovery(self):

        def recover():
            self.vehicle.is_connected.return_value = True
            return True

        self.vehicle.recover_ecu.side_effect = recover

        self.supervisor.connect()
        self.wait_state(ConnectionState.CONNECTED)

        stats = self.supervisor.statistics()

        self.assertEqual(
            stats["successful_ecu_recoveries"], 1
        )

        self.assertEqual(
            stats["successful_connections"], 1
        )

        self.vehicle.connect_adapter.assert_called_once()

    def test_failed_ecu_recovery_retains_adapter(self):
        self.supervisor.connect()
        self.wait_state(ConnectionState.ADAPTER_ONLY)

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.recover_ecu.call_count >= 2
            )
        )

        self.wait_state(ConnectionState.ADAPTER_ONLY)

        self.assertFalse(
            self.supervisor.is_connected()
        )

        self.vehicle.connect_adapter.assert_called_once()
        self.vehicle.disconnect.assert_not_called()

    def test_ecu_loss_retains_adapter(self):
        self.vehicle.is_connected.return_value = True

        def downgrade():
            self.vehicle.is_connected.return_value = False
            return True

        self.vehicle.enter_adapter_only_mode.side_effect = (
            downgrade
        )

        self.supervisor.connect()
        self.wait_state(ConnectionState.CONNECTED)

        self.vehicle.health.state.return_value = (
            ConnectionState.DISCONNECTED
        )

        self.wait_state(ConnectionState.ADAPTER_ONLY)

        self.vehicle.enter_adapter_only_mode.assert_called_once()
        self.vehicle.disconnect.assert_not_called()

        stats = self.supervisor.statistics()

        self.assertEqual(
            stats["connection_losses"], 1
        )

        self.assertEqual(
            stats["adapter_connection_losses"], 0
        )

    def test_usb_loss_invalidates_transport(self):
        self.supervisor.connect()
        self.wait_state(ConnectionState.ADAPTER_ONLY)

        self.vehicle.is_adapter_connected.return_value = False
        self.vehicle.connect_adapter.return_value = False

        self.assertTrue(
            self.wait_until(
                lambda: (
                    self.vehicle
                    .invalidate_transport_readings.called
                )
            )
        )

        self.assertTrue(
            self.wait_until(
                lambda: (
                    self.vehicle.connect_adapter.call_count >= 2
                )
            )
        )

        stats = self.supervisor.statistics()

        self.assertEqual(
            stats["adapter_connection_losses"], 1
        )

    def test_adapter_only_shutdown(self):
        self.supervisor.connect()
        self.wait_state(ConnectionState.ADAPTER_ONLY)

        self.supervisor.disconnect()

        self.assertFalse(
            self.supervisor.is_running()
        )

        self.assertEqual(
            self.supervisor.state(),
            ConnectionState.DISCONNECTED,
        )

        self.vehicle.disconnect.assert_called()

    def test_recovery_without_ecu_does_not_count_success(self):
        self.supervisor.connect()

        self.assertTrue(
            self.wait_until(
                lambda: (
                    self.supervisor.statistics()[
                        "ecu_recovery_attempts"
                    ] >= 2
                )
            )
        )

        stats = self.supervisor.statistics()

        self.assertEqual(
            stats["successful_connections"], 0
        )

        self.assertEqual(
            stats["successful_ecu_recoveries"], 0
        )


class TestTransportInvalidation(unittest.TestCase):

    def test_all_readings_invalidated(self):
        vehicle = OBDVehicle()

        vehicle.cache.update("engine_rpm", 700)
        vehicle.cache.update("battery_voltage", 13.2)

        previous = vehicle.cache.statistics()

        vehicle.invalidate_transport_readings()

        snapshot = vehicle.read()

        self.assertIsNone(snapshot.engine_rpm)
        self.assertIsNone(snapshot.battery_voltage)

        self.assertEqual(
            vehicle.cache.statistics(),
            previous,
        )

    def test_cleanup_failure_blocks_reopening(self):
        vehicle = OBDVehicle()

        vehicle._connection = MagicMock()

        vehicle._connection.close.side_effect = (
            OSError("Simulated close failure")
        )

        with self.assertRaises(OSError):
            vehicle.disconnect()

        with self.assertRaisesRegex(
            RuntimeError,
            "Previous serial cleanup failed",
        ):
            vehicle.connect_adapter()


class TestTerminalAdapterOnly(unittest.TestCase):

    def test_adapter_only_rendering(self):
        cache = TelemetryCache()

        cache.update("engine_rpm", 700)
        cache.update("battery_voltage", 13.2)

        output = io.StringIO()

        console = Console(
            file=output,
            width=180,
            color_system=None,
        )

        console.print(
            TerminalDashboard().render(
                cache.snapshot(),
                source="OBD",
                connection_state=ConnectionState.ADAPTER_ONLY,
            )
        )

        rendered = output.getvalue()

        self.assertIn(
            "ADAPTER ONLY",
            rendered,
        )

        battery = next(
            line for line in rendered.splitlines()
            if "Battery Voltage" in line
        )

        rpm = next(
            line for line in rendered.splitlines()
            if "Engine Speed" in line
        )

        self.assertIn("FRESH", battery)
        self.assertIn("STALE", rpm)


if __name__ == "__main__":
    unittest.main()
