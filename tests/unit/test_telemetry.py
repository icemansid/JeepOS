import unittest
from datetime import datetime, timedelta, timezone

from src.obd.telemetry import (
    SensorReading,
    SensorStatus,
    VehicleTelemetry,
)


class TestSensorReading(unittest.TestCase):

    def test_initial_state(self):
        sensor = SensorReading()

        self.assertIsNone(sensor.value)
        self.assertIsNone(sensor.timestamp)
        self.assertIsNone(sensor.age_seconds())
        self.assertIsNone(sensor.success_rate())
        self.assertEqual(
            sensor.status(),
            SensorStatus.UNAVAILABLE,
        )

    def test_successful_reading(self):
        sensor = SensorReading()
        sensor.update(1056)

        self.assertEqual(sensor.value, 1056)
        self.assertEqual(sensor.successful_requests, 1)
        self.assertEqual(sensor.status(), SensorStatus.FRESH)
        self.assertEqual(sensor.success_rate(), 100.0)

    def test_zero_is_valid(self):
        sensor = SensorReading()
        sensor.update(0)

        self.assertEqual(sensor.value, 0)
        self.assertEqual(sensor.status(), SensorStatus.FRESH)

    def test_failed_request_retains_value(self):
        sensor = SensorReading()
        sensor.update(1056)

        original_timestamp = sensor.timestamp

        sensor.record_failure()

        self.assertEqual(sensor.value, 1056)
        self.assertEqual(sensor.timestamp, original_timestamp)
        self.assertEqual(sensor.failed_requests, 1)
        self.assertEqual(sensor.consecutive_failures, 1)
        self.assertEqual(sensor.success_rate(), 50.0)

    def test_failure_without_previous_reading(self):
        sensor = SensorReading()
        sensor.record_failure()

        self.assertIsNone(sensor.value)
        self.assertEqual(
            sensor.status(),
            SensorStatus.UNAVAILABLE,
        )

    def test_stale_reading(self):
        sensor = SensorReading()
        sensor.update(1056)

        sensor.timestamp = (
            datetime.now(timezone.utc)
            - timedelta(seconds=10)
        )

        self.assertEqual(
            sensor.status(max_age_seconds=2),
            SensorStatus.STALE,
        )

    def test_recovery(self):
        sensor = SensorReading()
        sensor.update(1056)
        sensor.record_failure()
        sensor.record_failure()
        sensor.update(850)

        self.assertEqual(sensor.value, 850)
        self.assertEqual(sensor.consecutive_failures, 0)
        self.assertEqual(sensor.failed_requests, 2)
        self.assertEqual(sensor.successful_requests, 2)
        self.assertEqual(sensor.status(), SensorStatus.FRESH)

    def test_unsupported_sensor(self):
        sensor = SensorReading(supported=False)

        self.assertEqual(
            sensor.status(),
            SensorStatus.UNSUPPORTED,
        )

    def test_serialization(self):
        sensor = SensorReading()
        sensor.update(14.4)

        result = sensor.as_dict()

        self.assertEqual(result["value"], 14.4)
        self.assertEqual(result["successful_requests"], 1)
        self.assertIsInstance(result["timestamp"], str)


class TestVehicleTelemetry(unittest.TestCase):

    def test_empty_snapshot(self):
        telemetry = VehicleTelemetry.empty()

        self.assertIsNone(telemetry.engine_rpm)
        self.assertIsNone(telemetry.manifold_pressure_kpa)
        self.assertIsNone(telemetry.ignition_timing_deg)
        self.assertEqual(telemetry.sensors, {})

    def test_backward_compatibility(self):
        telemetry = VehicleTelemetry(
            timestamp=datetime.now(timezone.utc),
            engine_rpm=1056,
            vehicle_speed_mph=0,
            coolant_temp_f=48.2,
            battery_voltage=14.4,
        )

        self.assertEqual(telemetry.engine_rpm, 1056)
        self.assertEqual(telemetry.vehicle_speed_mph, 0)
        self.assertFalse(telemetry.is_stale())

    def test_independent_sensor_dictionaries(self):
        first = VehicleTelemetry.empty()
        second = VehicleTelemetry.empty()

        first.sensors["engine_rpm"] = SensorReading()

        self.assertEqual(second.sensors, {})

    def test_snapshot_serialization(self):
        telemetry = VehicleTelemetry.empty()
        telemetry.engine_rpm = 1056

        sensor = SensorReading()
        sensor.update(1056)

        telemetry.sensors["engine_rpm"] = sensor

        result = telemetry.as_dict()

        self.assertEqual(result["engine_rpm"], 1056)
        self.assertEqual(
            result["sensors"]["engine_rpm"]["value"],
            1056,
        )


if __name__ == "__main__":
    unittest.main()
