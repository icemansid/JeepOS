import time
import unittest

from src.obd.cache import TelemetryCache
from src.obd.poller import SensorPoller
from src.obd.mock_reader import MockSensorReader
from src.obd.telemetry import SensorStatus


class TestSensorPoller(unittest.TestCase):

    def setUp(self):
        self.cache = TelemetryCache()

        self.reader = MockSensorReader(
            simulate_latency=False,
            seed=42,
        )

        self.poller = SensorPoller(
            self.cache,
            self.reader,
        )

        self.addCleanup(self.poller.stop)

    def wait_until(self, condition, timeout=3.0):
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            if condition():
                return True

            time.sleep(0.01)

        return condition()

    def test_start_and_stop(self):
        self.poller.start()

        self.assertTrue(self.poller.is_running())
        self.assertTrue(self.poller.stop())
        self.assertFalse(self.poller.is_running())

    def test_duplicate_start(self):
        self.poller.start()
        original_thread = self.poller._thread

        self.poller.start()

        self.assertIs(
            original_thread,
            self.poller._thread,
        )

    def test_restart(self):
        self.poller.start()
        self.assertTrue(self.poller.stop())

        self.poller.start()
        self.assertTrue(self.poller.is_running())

    def test_sensor_polling(self):
        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: all(
                    sensor.value is not None
                    for sensor in
                    self.cache.snapshot().sensors.values()
                )
            )
        )

        snapshot = self.cache.snapshot()

        self.assertIsNotNone(snapshot.engine_rpm)
        self.assertIsNotNone(snapshot.battery_voltage)

    def test_polling_frequency(self):
        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "engine_rpm"
                ).successful_requests >= 3
            )
        )

        rpm = self.cache.get_sensor("engine_rpm")
        coolant = self.cache.get_sensor("coolant_temp_f")

        self.assertGreater(
            rpm.successful_requests,
            coolant.successful_requests,
        )

    def test_unsupported_sensor(self):
        self.cache.set_supported(
            "engine_rpm",
            False,
        )

        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "battery_voltage"
                ).successful_requests > 0
            )
        )

        sensor = self.cache.get_sensor("engine_rpm")

        self.assertEqual(sensor.successful_requests, 0)
        self.assertEqual(sensor.failed_requests, 0)

        self.assertEqual(
            self.cache.get_status("engine_rpm"),
            SensorStatus.UNSUPPORTED,
        )

    def test_failed_requests(self):
        self.reader.failure_rate = 1.0
        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "engine_rpm"
                ).failed_requests > 0
            )
        )

        self.assertIsNone(
            self.cache.snapshot().engine_rpm
        )

    def test_reader_exception(self):

        def failing_reader(name):
            raise RuntimeError("Simulated serial error")

        self.poller.reader = failing_reader
        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "engine_rpm"
                ).failed_requests > 0
            )
        )

        self.assertTrue(self.poller.is_running())

    def test_recovery_after_failure(self):
        self.reader.connected = False
        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "engine_rpm"
                ).failed_requests > 0
            )
        )

        self.reader.connected = True

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.get_sensor(
                    "engine_rpm"
                ).successful_requests > 0
            )
        )

        sensor = self.cache.get_sensor("engine_rpm")

        self.assertEqual(sensor.consecutive_failures, 0)
        self.assertIsNotNone(sensor.value)

    def test_engine_off(self):
        self.reader.engine_running = False
        self.poller.start()

        self.assertTrue(
            self.wait_until(
                lambda: self.cache.snapshot().engine_rpm
                is not None
            )
        )

        self.assertEqual(
            self.cache.snapshot().engine_rpm,
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
