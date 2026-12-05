"""Tests for controlled ECU recovery and adapter transitions."""

import time
import unittest

from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import obd

from obd.OBDResponse import OBDResponse

from src.obd.cache import TelemetryCache
from src.obd.health import ConnectionHealth, ConnectionState
from src.obd.sensors import SENSORS
from src.obd.telemetry import SensorStatus
from src.obd.vehicle import OBDVehicle


class TestRecoveryResets(unittest.TestCase):

    def test_cache_preserves_battery(self):
        cache = TelemetryCache()

        cache.update("battery_voltage", 12.5)
        cache.record_failure("battery_voltage")

        before = cache.get_sensor("battery_voltage")

        cache.reset_for_recovery()

        self.assertEqual(
            cache.get_sensor("battery_voltage"),
            before,
        )

    def test_cache_invalidates_ecu_readings(self):
        cache = TelemetryCache()

        for name in SENSORS:
            cache.update(name, 10.0)

        cache.reset_for_recovery()

        for name in SENSORS:
            if name == "battery_voltage":
                continue

            sensor = cache.get_sensor(name)

            self.assertIsNone(sensor.value)
            self.assertIsNone(sensor.timestamp)

            self.assertEqual(
                cache.get_status(name),
                SensorStatus.UNAVAILABLE,
            )

    def test_cache_preserves_capabilities(self):
        cache = TelemetryCache()

        cache.set_supported("intake_temp_f", False)

        cache.reset_for_recovery()

        self.assertEqual(
            cache.get_status("intake_temp_f"),
            SensorStatus.UNSUPPORTED,
        )

    def test_cache_preserves_statistics(self):
        cache = TelemetryCache()

        for name in SENSORS:
            cache.update(name, 10.0)
            cache.record_failure(name)

        before = cache.statistics()

        cache.reset_for_recovery()

        self.assertEqual(
            cache.statistics(),
            before,
        )

    def test_cache_clears_ecu_failure_streak(self):
        cache = TelemetryCache()

        cache.record_failure("engine_rpm")
        cache.record_failure("engine_rpm")

        cache.reset_for_recovery()

        sensor = cache.get_sensor("engine_rpm")

        self.assertEqual(sensor.failed_requests, 2)
        self.assertEqual(sensor.consecutive_failures, 0)

    def test_health_preserves_totals(self):
        health = ConnectionHealth()

        health.record_success()
        health.record_failure()
        health.record_failure()

        health.reset_for_recovery()

        stats = health.statistics()

        self.assertEqual(stats["successful_requests"], 1)
        self.assertEqual(stats["failed_requests"], 2)
        self.assertEqual(stats["consecutive_failures"], 0)

    def test_health_restarts_monitoring(self):
        health = ConnectionHealth()

        health.record_success()

        health.reset_for_recovery()

        self.assertEqual(
            health.state(),
            ConnectionState.CONNECTING,
        )

        self.assertIsNone(
            health.statistics()["last_success_age"]
        )

    def test_health_accumulates_after_recovery(self):
        health = ConnectionHealth()

        health.record_success()
        health.reset_for_recovery()
        health.record_success()

        self.assertEqual(
            health.statistics()["successful_requests"],
            2,
        )

        self.assertEqual(
            health.state(),
            ConnectionState.CONNECTED,
        )


class TestVehicleRecovery(unittest.TestCase):

    def setUp(self):
        self.vehicle = OBDVehicle(port="/dev/test-obd")

        self.resolve = self.start_patch(
            "src.obd.vehicle.resolve_port"
        )

        self.resolve.return_value = "/dev/test-obd"

        self.constructor = self.start_patch(
            "src.obd.vehicle.obd.OBD"
        )

        self.adapter = self.make_connection(False)
        self.ecu = self.make_connection(True)

        self.constructor.side_effect = [
            self.adapter,
            self.ecu,
        ]

        self.addCleanup(self.vehicle.disconnect)

    def start_patch(self, target):
        patcher = patch(target)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def make_connection(self, verified):
        connection = MagicMock()

        connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
            if verified
            else obd.OBDStatus.ELM_CONNECTED
        )

        connection.is_connected.return_value = verified
        connection.supports.return_value = True

        connection.protocol_name.return_value = (
            "SAE J1850 VPW"
        )

        connection.query.side_effect = (
            self.valid_response
        )

        return connection

    def valid_response(self, command):
        if command.command == b"0100":
            message = SimpleNamespace(
                data=bytearray.fromhex(
                    "41 00 BF BE B9 90"
                ),
                ecu=command.ecu,
            )

            return command([message])

        if command.command == b"ATRV":
            response = MagicMock()
            response.is_null.return_value = False

            response.value = obd.Unit.Quantity(
                12.5,
                "volt",
            )

            return response

        if command.command == b"010C":
            response = MagicMock()
            response.is_null.return_value = False

            response.value = obd.Unit.Quantity(
                850,
                "rpm",
            )

            return response

        return OBDResponse(command)

    def wait_until(self, condition, timeout=3.0):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if condition():
                return True

            time.sleep(0.01)

        return condition()

    def test_successful_ecu_recovery(self):
        with patch.object(self.vehicle.poller, "start"):
            self.assertTrue(self.vehicle.connect_adapter())
            self.assertFalse(self.vehicle.is_connected())

            self.assertTrue(self.vehicle.recover_ecu())

            self.assertTrue(self.vehicle.is_connected())
            self.assertTrue(
                self.vehicle.is_adapter_connected()
            )

            self.assertEqual(
                self.vehicle.poller.enabled_sensors(),
                frozenset(SENSORS),
            )

        self.adapter.close.assert_called_once()

        self.assertEqual(
            self.constructor.call_count,
            2,
        )

    def test_failed_recovery_retains_adapter(self):
        replacement = self.make_connection(False)

        self.constructor.side_effect = [
            self.adapter,
            replacement,
        ]

        with patch.object(self.vehicle.poller, "start"):
            self.assertTrue(self.vehicle.connect_adapter())

            self.assertFalse(self.vehicle.recover_ecu())

            self.assertTrue(
                self.vehicle.is_adapter_connected()
            )

            self.assertFalse(self.vehicle.is_connected())

            self.assertEqual(
                self.vehicle.poller.enabled_sensors(),
                frozenset({"battery_voltage"}),
            )

        self.adapter.close.assert_called_once()
        replacement.close.assert_not_called()

    def test_recovery_with_missing_adapter(self):
        missing = self.make_connection(False)

        missing.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        self.constructor.side_effect = [
            self.adapter,
            missing,
        ]

        with patch.object(self.vehicle.poller, "start"):
            self.assertTrue(self.vehicle.connect_adapter())

            self.assertFalse(self.vehicle.recover_ecu())

        self.assertFalse(self.vehicle.is_connected())

        self.assertFalse(
            self.vehicle.is_adapter_connected()
        )

        self.assertIsNone(self.vehicle._connection)

        missing.close.assert_called_once()

    def test_recovery_preserves_battery(self):
        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect_adapter()

            self.vehicle.cache.update(
                "battery_voltage", 12.5
            )

            before = self.vehicle.cache.get_sensor(
                "battery_voltage"
            )

            self.assertTrue(self.vehicle.recover_ecu())

            self.assertEqual(
                self.vehicle.cache.get_sensor(
                    "battery_voltage"
                ),
                before,
            )

    def test_recovery_preserves_statistics(self):
        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect_adapter()

            self.vehicle.cache.update(
                "engine_rpm", 850
            )

            self.vehicle.cache.record_failure(
                "engine_rpm"
            )

            self.vehicle.health.record_success()
            self.vehicle.health.record_failure()

            self.assertTrue(self.vehicle.recover_ecu())

            sensor = self.vehicle.cache.get_sensor(
                "engine_rpm"
            )

            self.assertEqual(sensor.successful_requests, 1)
            self.assertEqual(sensor.failed_requests, 1)
            self.assertIsNone(sensor.value)

            stats = self.vehicle.health.statistics()

            self.assertEqual(stats["successful_requests"], 1)
            self.assertEqual(stats["failed_requests"], 1)

    def test_transition_to_adapter_only(self):
        self.constructor.side_effect = [self.ecu]

        with patch.object(self.vehicle.poller, "start"):
            self.assertTrue(self.vehicle.connect())

            self.assertTrue(
                self.vehicle.enter_adapter_only_mode()
            )

        self.assertFalse(self.vehicle.is_connected())

        self.assertTrue(
            self.vehicle.is_adapter_connected()
        )

        self.assertEqual(
            self.vehicle.poller.enabled_sensors(),
            frozenset({"battery_voltage"}),
        )

        self.ecu.close.assert_not_called()

    def test_transition_invalidates_ecu_values(self):
        self.constructor.side_effect = [self.ecu]

        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect()

            self.vehicle.cache.update(
                "engine_rpm", 850
            )

            self.vehicle.cache.update(
                "battery_voltage", 12.5
            )

            self.vehicle.enter_adapter_only_mode()

        snapshot = self.vehicle.read()

        self.assertIsNone(snapshot.engine_rpm)
        self.assertEqual(snapshot.battery_voltage, 12.5)

    def test_transition_preserves_capabilities(self):
        self.constructor.side_effect = [self.ecu]

        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect()

            self.vehicle.cache.set_supported(
                "intake_temp_f", False
            )

            before = {
                name: self.vehicle.cache.get_sensor(
                    name
                ).supported
                for name in SENSORS
            }

            self.vehicle.enter_adapter_only_mode()

            after = {
                name: self.vehicle.cache.get_sensor(
                    name
                ).supported
                for name in SENSORS
            }

        self.assertEqual(before, after)

    def test_transition_without_adapter(self):
        self.assertFalse(
            self.vehicle.enter_adapter_only_mode()
        )

        self.assertFalse(
            self.vehicle.poller.is_running()
        )

    def test_recovery_aborts_if_worker_cannot_stop(self):
        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect_adapter()

        with patch.object(
            self.vehicle.poller,
            "stop",
            return_value=False,
        ):
            with self.assertRaises(RuntimeError):
                self.vehicle.recover_ecu()

        self.adapter.close.assert_not_called()
        self.constructor.assert_called_once()

        self.assertIs(
            self.vehicle._connection,
            self.adapter,
        )

    def test_transition_aborts_if_worker_cannot_stop(self):
        self.constructor.side_effect = [self.ecu]

        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect()

        with patch.object(
            self.vehicle.poller,
            "stop",
            return_value=False,
        ):
            with self.assertRaises(RuntimeError):
                self.vehicle.enter_adapter_only_mode()

        self.assertTrue(self.vehicle.is_connected())
        self.ecu.close.assert_not_called()

    def test_serial_recovery_order(self):
        events = []

        self.adapter.close.side_effect = (
            lambda: events.append("close")
        )

        def construct(**kwargs):
            events.append("open")
            return self.ecu

        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect_adapter()

            self.constructor.side_effect = construct

            with patch.object(
                self.vehicle.poller,
                "stop",
                side_effect=lambda **kwargs: (
                    events.append("stop") or True
                ),
            ):
                self.assertTrue(
                    self.vehicle.recover_ecu()
                )

        self.assertEqual(
            events,
            ["stop", "close", "stop", "open"],
        )

    def test_recovery_with_real_polling_worker(self):
        self.assertTrue(self.vehicle.connect_adapter())

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.read().battery_voltage
                is not None
            )
        )

        old_worker = self.vehicle.poller._thread

        def assert_worker_stopped():
            self.assertFalse(old_worker.is_alive())

        self.adapter.close.side_effect = (
            assert_worker_stopped
        )

        self.assertTrue(self.vehicle.recover_ecu())

        self.assertFalse(old_worker.is_alive())

        self.assertIsNot(
            self.vehicle.poller._thread,
            old_worker,
        )

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.read().engine_rpm
                == 850
            )
        )

        self.assertTrue(self.vehicle.is_connected())

    def test_real_worker_adapter_only_transition(self):
        self.constructor.side_effect = [self.ecu]

        self.assertTrue(self.vehicle.connect())

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.read().engine_rpm
                == 850
            )
        )

        self.assertTrue(
            self.vehicle.enter_adapter_only_mode()
        )

        self.assertFalse(self.vehicle.is_connected())

        self.assertIsNone(
            self.vehicle.read().engine_rpm
        )

        self.assertTrue(self.vehicle.poller.stop())

        self.ecu.query.reset_mock()

        before = self.vehicle.cache.get_sensor(
            "battery_voltage"
        ).successful_requests

        self.vehicle.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.vehicle.cache.get_sensor(
                    "battery_voltage"
                ).successful_requests > before
            )
        )

        self.assertTrue(self.vehicle.poller.stop())

        for call in self.ecu.query.call_args_list:
            self.assertEqual(
                call.args[0].command,
                b"ATRV",
            )

    def test_repeated_recovery_attempts(self):
        replacement = self.make_connection(False)

        self.constructor.side_effect = [
            self.adapter,
            replacement,
            self.ecu,
        ]

        with patch.object(self.vehicle.poller, "start"):
            self.vehicle.connect_adapter()

            self.assertFalse(self.vehicle.recover_ecu())

            self.assertTrue(
                self.vehicle.is_adapter_connected()
            )

            self.assertTrue(self.vehicle.recover_ecu())

            self.assertTrue(self.vehicle.is_connected())

        self.assertEqual(self.constructor.call_count, 3)

        self.adapter.close.assert_called_once()
        replacement.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
