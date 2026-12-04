import unittest
from concurrent.futures import ThreadPoolExecutor

from src.obd.cache import TelemetryCache
from src.obd.sensors import SENSORS
from src.obd.telemetry import SensorStatus


class TestTelemetryCache(unittest.TestCase):

    def setUp(self):
        self.cache = TelemetryCache()

    def test_initial_state(self):
        snapshot = self.cache.snapshot()

        self.assertEqual(len(snapshot.sensors), len(SENSORS))
        self.assertIsNone(snapshot.engine_rpm)
        self.assertEqual(
            self.cache.get_status("engine_rpm"),
            SensorStatus.UNAVAILABLE,
        )

    def test_update(self):
        self.cache.update("engine_rpm", 1056)

        snapshot = self.cache.snapshot()

        self.assertEqual(snapshot.engine_rpm, 1056)
        self.assertEqual(
            snapshot.sensors["engine_rpm"].value,
            1056,
        )

    def test_zero_is_valid(self):
        self.cache.update("vehicle_speed_mph", 0)

        self.assertEqual(
            self.cache.snapshot().vehicle_speed_mph,
            0,
        )
        self.assertEqual(
            self.cache.get_status("vehicle_speed_mph"),
            SensorStatus.FRESH,
        )

    def test_failed_request(self):
        self.cache.update("engine_rpm", 1056)
        self.cache.record_failure("engine_rpm")

        sensor = self.cache.get_sensor("engine_rpm")

        self.assertEqual(sensor.value, 1056)
        self.assertEqual(sensor.failed_requests, 1)
        self.assertEqual(sensor.successful_requests, 1)

    def test_snapshot_timestamp(self):
        self.cache.update("engine_rpm", 1056)

        sensor = self.cache.get_sensor("engine_rpm")
        snapshot = self.cache.snapshot()

        self.assertEqual(
            snapshot.timestamp,
            sensor.timestamp,
        )

    def test_unsupported_sensor(self):
        self.cache.update("engine_rpm", 1056)
        self.cache.set_supported("engine_rpm", False)
        self.cache.update("engine_rpm", 2000)

        self.assertIsNone(
            self.cache.snapshot().engine_rpm
        )
        self.assertEqual(
            self.cache.get_status("engine_rpm"),
            SensorStatus.UNSUPPORTED,
        )

    def test_invalid_values(self):
        self.cache.update("engine_rpm", 850)

        for value in (None, float("nan"), float("inf")):
            self.cache.update("engine_rpm", value)

        sensor = self.cache.get_sensor("engine_rpm")

        self.assertEqual(sensor.value, 850)
        self.assertEqual(sensor.failed_requests, 3)

    def test_snapshot_isolation(self):
        self.cache.update("engine_rpm", 1056)

        snapshot = self.cache.snapshot()

        snapshot.engine_rpm = 9999
        snapshot.sensors["engine_rpm"].value = 9999

        self.assertEqual(
            self.cache.snapshot().engine_rpm,
            1056,
        )

    def test_sensor_isolation(self):
        self.cache.update("engine_rpm", 1056)

        sensor = self.cache.get_sensor("engine_rpm")
        sensor.value = 9999

        self.assertEqual(
            self.cache.get_sensor("engine_rpm").value,
            1056,
        )

    def test_reset(self):
        self.cache.update("engine_rpm", 1056)
        self.cache.set_supported("intake_temp_f", False)

        self.cache.reset()

        self.assertIsNone(
            self.cache.snapshot().engine_rpm
        )
        self.assertEqual(
            self.cache.get_status("intake_temp_f"),
            SensorStatus.UNSUPPORTED,
        )
        self.assertEqual(
            self.cache.statistics()["total_requests"],
            0,
        )

    def test_statistics(self):
        self.cache.update("engine_rpm", 1056)
        self.cache.update("battery_voltage", 14.4)
        self.cache.record_failure("engine_rpm")

        stats = self.cache.statistics()

        self.assertEqual(stats["successful_requests"], 2)
        self.assertEqual(stats["failed_requests"], 1)
        self.assertEqual(stats["total_requests"], 3)
        self.assertAlmostEqual(
            stats["success_rate"],
            66.6666667,
        )

    def test_concurrent_access(self):

        def writer():
            for value in range(1000):
                self.cache.update("engine_rpm", value)

        def reader():
            for _ in range(1000):
                snapshot = self.cache.snapshot()

                self.assertEqual(
                    snapshot.engine_rpm,
                    snapshot.sensors["engine_rpm"].value,
                )

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [
                executor.submit(writer),
                executor.submit(writer),
                executor.submit(reader),
                executor.submit(reader),
            ]

            for future in futures:
                future.result()

        self.assertEqual(
            self.cache.statistics()["successful_requests"],
            2000,
        )


if __name__ == "__main__":
    unittest.main()
