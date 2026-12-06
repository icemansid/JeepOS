"""Offline tests for structured Mode 01 diagnostic data."""

import json
import unittest

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import obd

from obd.decoders import status, fuel_status

from src.obd.cache import TelemetryCache
from src.obd.diagnostics import (
    FuelSystemStatus,
    ECUStatus,
    decode_fuel_status,
    decode_ecu_status,
)
from src.obd.profiles import (
    get_polling_profile,
    nominal_request_rate,
)
from src.obd.telemetry import SensorStatus
from src.obd.vehicle import OBDVehicle


def decode_frame(decoder, frame):
    return decoder([
        SimpleNamespace(
            data=bytearray.fromhex(frame)
        )
    ])


class TestDiagnosticStatus(unittest.TestCase):

    def setUp(self):
        self.cache = TelemetryCache(
            get_polling_profile("diagnostics")
        )

        self.raw_status = decode_frame(
            status, "41 01 82 07 05 04"
        )

        self.raw_fuel = decode_frame(
            fuel_status, "41 03 02 02"
        )

    def test_mil_and_count(self):
        value = decode_ecu_status(self.raw_status)

        self.assertIsInstance(value, ECUStatus)
        self.assertTrue(value.mil)
        self.assertEqual(value.dtc_count, 2)
        self.assertEqual(value.ignition_type, "spark")

    def test_mil_off_and_zero_count(self):
        raw = decode_frame(
            status, "41 01 00 07 05 00"
        )

        value = decode_ecu_status(raw)

        self.assertFalse(value.mil)
        self.assertEqual(value.dtc_count, 0)

    def test_readiness_counts(self):
        value = decode_ecu_status(self.raw_status)

        self.assertEqual(value.supported_monitors, 5)
        self.assertEqual(value.completed_monitors, 4)

        self.assertIn(
            "EVAPORATIVE_SYSTEM_MONITORING",
            value.incomplete_monitors,
        )

    def test_unsupported_monitor_has_no_completion(self):
        value = decode_ecu_status(self.raw_status)

        for monitor in value.monitors:
            if not monitor.available:
                self.assertIsNone(monitor.complete)

    def test_fuel_systems(self):
        value = decode_fuel_status(self.raw_fuel)

        self.assertIsInstance(value, FuelSystemStatus)
        self.assertIn("Closed loop", value.system_1)
        self.assertIn("Closed loop", value.system_2)

    def test_single_fuel_system(self):
        raw = decode_frame(
            fuel_status, "41 03 02 00"
        )

        value = decode_fuel_status(raw)

        self.assertIsNotNone(value.system_1)
        self.assertIsNone(value.system_2)

    def test_missing_fuel_status(self):
        raw = decode_frame(
            fuel_status, "41 03 00 00"
        )

        self.assertIsNone(decode_fuel_status(raw))
        self.assertIsNone(decode_fuel_status(("", "")))

    def test_malformed_fuel_status(self):
        for value in (None, 12, "closed", ("only one",)):
            self.assertIsNone(decode_fuel_status(value))

    def test_malformed_ecu_status(self):
        for value in (None, 12, "status", {}):
            self.assertIsNone(decode_ecu_status(value))

    def test_structured_cache_updates(self):
        fuel = decode_fuel_status(self.raw_fuel)
        ecu = decode_ecu_status(self.raw_status)

        self.cache.update("fuel_system_status", fuel)
        self.cache.update("ecu_status", ecu)

        self.assertEqual(
            self.cache.get_sensor("ecu_status").value,
            ecu,
        )

        self.assertEqual(
            self.cache.get_status("fuel_system_status"),
            SensorStatus.FRESH,
        )

    def test_wrong_value_type_rejected(self):
        self.cache.update("ecu_status", 12.5)

        sensor = self.cache.get_sensor("ecu_status")

        self.assertIsNone(sensor.value)
        self.assertEqual(sensor.failed_requests, 1)

    def test_structured_value_rejected_by_numeric_sensor(self):
        value = decode_ecu_status(self.raw_status)

        self.cache.update("engine_rpm", value)

        sensor = self.cache.get_sensor("engine_rpm")

        self.assertIsNone(sensor.value)
        self.assertEqual(sensor.failed_requests, 1)

    def test_json_serialization(self):
        self.cache.update(
            "ecu_status",
            decode_ecu_status(self.raw_status),
        )

        result = json.loads(
            json.dumps(self.cache.snapshot().as_dict())
        )

        value = result["sensors"]["ecu_status"]["value"]

        self.assertTrue(value["mil"])
        self.assertEqual(value["dtc_count"], 2)
        self.assertIsInstance(value["monitors"], list)

    def test_recovery_invalidates_status(self):
        self.cache.update(
            "ecu_status",
            decode_ecu_status(self.raw_status),
        )

        self.cache.reset_for_recovery()

        self.assertEqual(
            self.cache.get_status("ecu_status"),
            SensorStatus.UNAVAILABLE,
        )

        self.assertEqual(
            self.cache.get_sensor(
                "ecu_status"
            ).successful_requests,
            1,
        )

    def test_diagnostic_command_decoding(self):
        vehicle = OBDVehicle(
            polling_profile="diagnostics"
        )

        connection = MagicMock()
        connection.is_connected.return_value = True

        vehicle._connection = connection
        vehicle._ecu_verified = True

        for name, command, raw in (
            ("ecu_status", "STATUS", self.raw_status),
            (
                "fuel_system_status",
                "FUEL_STATUS",
                self.raw_fuel,
            ),
        ):
            response = MagicMock()
            response.is_null.return_value = False
            response.value = raw

            connection.query.return_value = response

            self.assertIsNotNone(vehicle._read_sensor(name))

            connection.query.assert_called_with(
                obd.commands[command]
            )

    def test_status_failure_does_not_trigger_ecu_health_failure(self):
        vehicle = OBDVehicle(
            polling_profile="diagnostics"
        )

        connection = MagicMock()
        connection.is_connected.return_value = True

        response = MagicMock()
        response.is_null.return_value = True

        connection.query.return_value = response

        vehicle._connection = connection
        vehicle._ecu_verified = True

        with patch.object(
            vehicle.health,
            "record_failure",
        ) as failure:

            self.assertIsNone(
                vehicle._read_sensor("fuel_system_status")
            )

            failure.assert_not_called()

    def test_profile_request_rate(self):
        self.assertEqual(
            len(get_polling_profile("standard")),
            9,
        )

        self.assertEqual(
            len(get_polling_profile("diagnostics")),
            15,
        )

        self.assertAlmostEqual(
            nominal_request_rate("diagnostics"),
            7.2,
        )


if __name__ == "__main__":
    unittest.main()
