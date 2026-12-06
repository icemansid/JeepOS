"""Tests for independent sensor polling eligibility."""

import time
import unittest

from threading import Event

from src.obd.cache import TelemetryCache
from src.obd.poller import SensorPoller
from src.obd.sensors import SENSORS
from src.obd.telemetry import SensorStatus


class TestPollingSelection(unittest.TestCase):

    def setUp(self):
        self.cache = TelemetryCache()

        self.poller = SensorPoller(
            self.cache,
            lambda name: 12.5,
        )

        self.addCleanup(self.poller.stop)

    def wait_until(self, condition, timeout=3.0):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if condition():
                return True

            time.sleep(0.01)

        return condition()

    def test_default_selection(self):
        self.assertEqual(
            self.poller.enabled_sensors(),
            frozenset(SENSORS),
        )

    def test_adapter_only_selection(self):
        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        self.assertEqual(
            self.poller.enabled_sensors(),
            frozenset({"battery_voltage"}),
        )

    def test_empty_selection(self):
        self.poller.set_enabled_sensors(set())

        self.assertEqual(
            self.poller.enabled_sensors(),
            frozenset(),
        )

    def test_invalid_sensor_rejected(self):
        with self.assertRaises(ValueError):
            self.poller.set_enabled_sensors(
                {"invalid_sensor"}
            )

    def test_invalid_selection_preserves_previous(self):
        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        with self.assertRaises(ValueError):
            self.poller.set_enabled_sensors(
                {"battery_voltage", "invalid_sensor"}
            )

        self.assertEqual(
            self.poller.enabled_sensors(),
            frozenset({"battery_voltage"}),
        )

    def test_restore_all_sensors(self):
        self.poller.set_enabled_sensors(set())
        self.poller.enable_all_sensors()

        self.assertEqual(
            self.poller.enabled_sensors(),
            frozenset(SENSORS),
        )

    def test_selection_is_immutable(self):
        selected = self.poller.enabled_sensors()

        self.assertIsInstance(selected, frozenset)

    def test_input_collection_is_copied(self):
        selected = {"battery_voltage"}

        self.poller.set_enabled_sensors(selected)

        selected.add("engine_rpm")

        self.assertEqual(
            self.poller.enabled_sensors(),
            frozenset({"battery_voltage"}),
        )

    def test_capabilities_preserved(self):
        self.cache.set_supported("engine_rpm", False)

        before = {
            name: self.cache.get_sensor(name).supported
            for name in SENSORS
        }

        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        self.poller.enable_all_sensors()

        after = {
            name: self.cache.get_sensor(name).supported
            for name in SENSORS
        }

        self.assertEqual(before, after)

    def test_adapter_only_polling(self):
        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "battery_voltage"
                ).successful_requests >= 2,
                timeout=12.0
            )
        )

        self.assertTrue(self.poller.stop())

        for name in SENSORS:
            if name == "battery_voltage":
                continue

            sensor = self.cache.get_sensor(name)

            self.assertTrue(sensor.supported)
            self.assertEqual(sensor.successful_requests, 0)
            self.assertEqual(sensor.failed_requests, 0)

            self.assertEqual(
                self.cache.get_status(name),
                SensorStatus.UNAVAILABLE,
            )

    def test_empty_selection_pauses_polling(self):
        called = Event()

        def reader(name):
            called.set()
            return 12.5

        self.poller.reader = reader
        self.poller.set_enabled_sensors(set())
        self.poller.start()

        self.assertFalse(called.wait(0.5))
        self.assertTrue(self.poller.is_running())

    def test_resume_from_empty_selection(self):
        self.poller.set_enabled_sensors(set())
        self.poller.start()

        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "battery_voltage"
                ).successful_requests > 0
            )
        )

    def test_expand_selection_while_running(self):
        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "battery_voltage"
                ).successful_requests > 0
            )
        )

        self.poller.enable_all_sensors()

        self.assertTrue(
            self.wait_until(
                lambda: all(
                    self.cache.get_sensor(
                        name
                    ).successful_requests > 0
                    for name in SENSORS
                )
            )
        )

    def test_unsupported_sensor_remains_excluded(self):
        self.cache.set_supported("engine_rpm", False)

        self.poller.set_enabled_sensors(
            {"engine_rpm", "battery_voltage"}
        )

        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "battery_voltage"
                ).successful_requests >= 2,
                timeout=12.0
            )
        )

        self.assertTrue(self.poller.stop())

        sensor = self.cache.get_sensor("engine_rpm")

        self.assertEqual(sensor.successful_requests, 0)
        self.assertEqual(sensor.failed_requests, 0)

        self.assertEqual(
            self.cache.get_status("engine_rpm"),
            SensorStatus.UNSUPPORTED,
        )

    def test_selection_preserved_across_restart(self):
        self.poller.set_enabled_sensors(
            {"battery_voltage"}
        )

        self.poller.start()
        self.assertTrue(self.poller.stop())

        self.poller.start()

        self.assertEqual(
            self.poller.enabled_sensors(),
            frozenset({"battery_voltage"}),
        )


if __name__ == "__main__":
    unittest.main()
