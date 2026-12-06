"""Historical telemetry serialization tests."""

import json
import unittest

from datetime import datetime, timedelta, timezone

from src.display.calibration import ThrottleCalibration

from src.history.serialization import serialize_telemetry

from src.obd.diagnostics import FuelSystemStatus
from src.obd.profiles import get_polling_profile
from src.obd.telemetry import SensorReading, VehicleTelemetry


class TestHistoricalSerialization(unittest.TestCase):

    def setUp(self):

        self.now = datetime(
            2026, 12, 6, 18, 0,
            tzinfo=timezone.utc,
        )

        self.calibration = ThrottleCalibration(
            closed_raw=30,
            open_raw=190,
        )

    def snapshot(
        self,
        name="engine_rpm",
        value=750,
        age=0,
        supported=True,
    ):

        timestamp = self.now - timedelta(
            seconds=age
        )

        return VehicleTelemetry(
            timestamp=self.now,
            sensors={
                name: SensorReading(
                    value=value,
                    timestamp=timestamp,
                    supported=supported,
                )
            },
        )

    def serialize(
        self,
        telemetry,
        source="obd",
        state="connected",
        profile="standard",
    ):

        return serialize_telemetry(
            telemetry,
            source=source,
            connection_state=state,
            observed_at=self.now,
            profile=profile,
            calibration=self.calibration,
        )

    def sensor(self, telemetry, name, **options):

        return self.serialize(
            telemetry,
            **options,
        )["sensors"][name]

    def test_standard_profile(self):

        result = self.serialize(
            self.snapshot()
        )

        self.assertEqual(
            len(result["sensors"]),
            9,
        )

    def test_fresh_value(self):

        value = self.sensor(
            self.snapshot(),
            "engine_rpm",
        )

        self.assertEqual(value["value"], 750)
        self.assertEqual(value["status"], "fresh")

    def test_zero_rpm_preserved(self):

        value = self.sensor(
            self.snapshot(value=0),
            "engine_rpm",
        )

        self.assertEqual(value["value"], 0)
        self.assertEqual(value["status"], "fresh")

    def test_zero_speed_preserved(self):

        value = self.sensor(
            self.snapshot(
                name="vehicle_speed_mph",
                value=0,
            ),
            "vehicle_speed_mph",
        )

        self.assertEqual(value["value"], 0)

    def test_missing_value(self):

        value = self.sensor(
            self.snapshot(value=None),
            "engine_rpm",
        )

        self.assertIsNone(value["value"])
        self.assertEqual(
            value["status"],
            "unavailable",
        )

    def test_stale_value_removed(self):

        value = self.sensor(
            self.snapshot(age=60),
            "engine_rpm",
        )

        self.assertIsNone(value["value"])
        self.assertEqual(value["status"], "stale")

    def test_stale_timestamp_preserved(self):

        value = self.sensor(
            self.snapshot(age=60),
            "engine_rpm",
        )

        self.assertEqual(
            value["timestamp"],
            (self.now - timedelta(seconds=60)).isoformat(),
        )

    def test_unsupported_sensor(self):

        value = self.sensor(
            self.snapshot(supported=False),
            "engine_rpm",
        )

        self.assertIsNone(value["value"])
        self.assertEqual(
            value["status"],
            "unsupported",
        )

    def test_future_timestamp_rejected(self):

        value = self.sensor(
            self.snapshot(age=-5),
            "engine_rpm",
        )

        self.assertIsNone(value["value"])
        self.assertEqual(value["status"], "invalid")

    def test_invalid_numeric_value(self):

        for number in (
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
        ):

            with self.subTest(number=number):

                value = self.sensor(
                    self.snapshot(value=number),
                    "engine_rpm",
                )

                self.assertIsNone(value["value"])
                self.assertEqual(
                    value["status"],
                    "invalid",
                )

    def test_disconnected_ecu(self):

        value = self.sensor(
            self.snapshot(),
            "engine_rpm",
            state="disconnected",
        )

        self.assertIsNone(value["value"])

    def test_reconnecting_ecu(self):

        value = self.sensor(
            self.snapshot(),
            "engine_rpm",
            state="reconnecting",
        )

        self.assertIsNone(value["value"])

    def test_degraded_ecu_fresh_value(self):

        value = self.sensor(
            self.snapshot(),
            "engine_rpm",
            state="degraded",
        )

        self.assertEqual(value["value"], 750)

    def test_adapter_only_voltage(self):

        value = self.sensor(
            self.snapshot(
                name="battery_voltage",
                value=12.8,
            ),
            "battery_voltage",
            state="adapter_only",
        )

        self.assertEqual(value["value"], 12.8)
        self.assertEqual(value["status"], "fresh")

    def test_adapter_only_ecu_value_removed(self):

        value = self.sensor(
            self.snapshot(),
            "engine_rpm",
            state="adapter_only",
        )

        self.assertIsNone(value["value"])

    def test_physical_missing_sensor_not_invented(self):

        telemetry = VehicleTelemetry(
            timestamp=self.now,
            engine_rpm=750,
        )

        value = self.sensor(
            telemetry,
            "engine_rpm",
        )

        self.assertIsNone(value["value"])

    def test_simulated_value_fallback(self):

        telemetry = VehicleTelemetry(
            timestamp=self.now,
            engine_rpm=750,
        )

        value = self.sensor(
            telemetry,
            "engine_rpm",
            source="simulator",
        )

        self.assertEqual(value["value"], 750)

    def test_calibrated_closed_throttle(self):

        raw = 30 / 255 * 100

        value = self.sensor(
            self.snapshot(
                name="throttle_position_pct",
                value=raw,
            ),
            "throttle_position_pct",
        )

        self.assertAlmostEqual(value["value"], 0)
        self.assertAlmostEqual(value["raw_value"], raw)

    def test_calibrated_open_throttle(self):

        raw = 190 / 255 * 100

        value = self.sensor(
            self.snapshot(
                name="throttle_position_pct",
                value=raw,
            ),
            "throttle_position_pct",
        )

        self.assertAlmostEqual(value["value"], 100)
        self.assertAlmostEqual(value["raw_value"], raw)

    def test_simulated_throttle_unchanged(self):

        value = self.sensor(
            self.snapshot(
                name="throttle_position_pct",
                value=50,
            ),
            "throttle_position_pct",
            source="simulator",
        )

        self.assertEqual(value["value"], 50)

    def test_diagnostic_profile(self):

        result = self.serialize(
            self.snapshot(),
            profile="diagnostics",
        )

        self.assertGreater(
            len(result["sensors"]),
            9,
        )

    def test_fuel_trim(self):

        value = self.sensor(
            self.snapshot(
                name="short_fuel_trim_1_pct",
                value=-2.5,
            ),
            "short_fuel_trim_1_pct",
            profile="diagnostics",
        )

        self.assertEqual(value["value"], -2.5)

    def test_structured_fuel_status(self):

        configs = get_polling_profile("diagnostics")

        name = next(
            name
            for name, config in configs.items()
            if config.command == "FUEL_STATUS"
        )

        value = self.sensor(
            self.snapshot(
                name=name,
                value=FuelSystemStatus(
                    system_1="Closed loop",
                    system_2=None,
                ),
            ),
            name,
            profile="diagnostics",
        )

        self.assertEqual(value["status"], "fresh")

        self.assertIsInstance(
            value["value"],
            dict,
        )

    def test_json_compatibility(self):

        result = self.serialize(
            self.snapshot()
        )

        encoded = json.dumps(
            result,
            allow_nan=False,
        )

        self.assertEqual(
            json.loads(encoded),
            result,
        )

    def test_invalid_source(self):

        with self.assertRaises(ValueError):

            self.serialize(
                self.snapshot(),
                source="invalid",
            )


if __name__ == "__main__":
    unittest.main()
