import unittest
from types import SimpleNamespace

from unittest.mock import MagicMock, patch

import obd

from src.obd.vehicle import OBDVehicle


def make_pid_response(command, bitmap="BF BE B9 90"):
    """Return a decoded engine ECU capability response."""

    if command.command != b"0100":
        raise AssertionError(
            f"Unexpected discovery command: {command}"
        )

    message = SimpleNamespace(
        data=bytearray.fromhex("41 00 " + bitmap),
        ecu=command.ecu,
    )

    return command([message])



class TestOBDVehicle(unittest.TestCase):

    def setUp(self):
        self.vehicle = OBDVehicle(port="/dev/test-obd")

        self.connection = MagicMock()

        self.connection.is_connected.return_value = True
        self.connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )
        self.connection.supports.return_value = True

        self.connection.protocol_name.return_value = (
            "SAE J1850 VPW"
        )

        self.vehicle._connection = self.connection
        self.vehicle._ecu_verified = True

        self.addCleanup(self.vehicle.disconnect)

    def set_response(self, value, unit):
        response = MagicMock()

        response.is_null.return_value = False
        response.value = obd.Unit.Quantity(value, unit)

        self.connection.query.return_value = response

    def test_connected(self):
        self.assertTrue(
            self.vehicle.is_connected()
        )

    def test_disconnected(self):
        self.connection.is_connected.return_value = False

        self.assertFalse(
            self.vehicle.is_connected()
        )

    def test_rpm(self):
        self.set_response(1056, "rpm")

        self.assertEqual(
            self.vehicle._read_sensor("engine_rpm"),
            1056,
        )

    def test_speed_conversion(self):
        self.set_response(100, "km/h")

        self.assertAlmostEqual(
            self.vehicle._read_sensor(
                "vehicle_speed_mph"
            ),
            62.1371,
            places=3,
        )

    def test_temperature_conversion(self):
        self.set_response(9, "degC")

        self.assertAlmostEqual(
            self.vehicle._read_sensor(
                "coolant_temp_f"
            ),
            48.2,
            places=2,
        )

    def test_battery_voltage(self):
        self.set_response(14.4, "volt")

        self.assertAlmostEqual(
            self.vehicle._read_sensor(
                "battery_voltage"
            ),
            14.4,
        )

    def test_manifold_pressure(self):
        self.set_response(40, "kilopascal")

        self.assertEqual(
            self.vehicle._read_sensor(
                "manifold_pressure_kpa"
            ),
            40,
        )

    def test_percentage(self):
        self.set_response(11.76, "percent")

        self.assertAlmostEqual(
            self.vehicle._read_sensor(
                "throttle_position_pct"
            ),
            11.76,
        )

    def test_ignition_timing(self):
        self.set_response(4, "degree")

        self.assertEqual(
            self.vehicle._read_sensor(
                "ignition_timing_deg"
            ),
            4,
        )

    def test_zero_rpm(self):
        self.set_response(0, "rpm")

        self.assertEqual(
            self.vehicle._read_sensor("engine_rpm"),
            0,
        )

    def test_null_response(self):
        response = MagicMock()
        response.is_null.return_value = True

        self.connection.query.return_value = response

        self.assertIsNone(
            self.vehicle._read_sensor("engine_rpm")
        )

    def test_read_while_disconnected(self):
        self.connection.is_connected.return_value = False

        self.assertIsNone(
            self.vehicle._read_sensor("engine_rpm")
        )

        self.connection.query.assert_not_called()

    def test_cached_snapshot(self):
        self.vehicle.cache.update(
            "engine_rpm",
            1056,
        )

        self.assertEqual(
            self.vehicle.read().engine_rpm,
            1056,
        )

    def test_disconnect(self):
        self.vehicle.disconnect()

        self.connection.close.assert_called_once()

        self.assertFalse(
            self.vehicle.is_connected()
        )

    @patch("src.obd.vehicle.obd.OBD")
    def test_connection_failure(self, mock_obd):
        vehicle = OBDVehicle(port="/dev/test-obd")
        self.addCleanup(vehicle.disconnect)

        connection = mock_obd.return_value

        connection.is_connected.return_value = False
        connection.status.return_value = (
            obd.OBDStatus.NOT_CONNECTED
        )

        self.assertFalse(vehicle.connect())

        connection.close.assert_called_once()

        self.assertFalse(
            vehicle.poller.is_running()
        )

    @patch("src.obd.vehicle.obd.OBD")
    def test_successful_connection(self, mock_obd):
        vehicle = OBDVehicle(port="/dev/test-obd")
        self.addCleanup(vehicle.disconnect)

        connection = mock_obd.return_value

        connection.is_connected.return_value = True
        connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )
        connection.query.side_effect = (
            make_pid_response
        )
        connection.supports.return_value = True

        with patch.object(vehicle.poller, "start") as start:
            self.assertTrue(vehicle.connect())
            start.assert_called_once()

        self.assertEqual(
            connection.supports.call_count,
            9,
        )

    @patch("src.obd.vehicle.obd.OBD")
    def test_unsupported_sensor_discovery(self, mock_obd):
        vehicle = OBDVehicle(port="/dev/test-obd")
        self.addCleanup(vehicle.disconnect)

        connection = mock_obd.return_value

        connection.is_connected.return_value = True
        connection.status.return_value = (
            obd.OBDStatus.CAR_CONNECTED
        )
        connection.query.side_effect = (
            make_pid_response
        )

        connection.supports.side_effect = (
            lambda command:
            command.name != "INTAKE_TEMP"
        )

        connection.query.side_effect = (
            lambda command:
            make_pid_response(command, "BF BC B9 90")
        )

        with patch.object(vehicle.poller, "start"):
            self.assertTrue(vehicle.connect())

        sensor = vehicle.cache.get_sensor(
            "intake_temp_f"
        )

        self.assertFalse(sensor.supported)


    def test_ecu_health_success(self):
        self.set_response(1056, "rpm")
        self.vehicle._read_sensor("engine_rpm")

        stats = self.vehicle.health.statistics()

        self.assertEqual(
            stats["successful_requests"], 1
        )

    def test_ecu_health_failure(self):
        response = MagicMock()
        response.is_null.return_value = True
        self.connection.query.return_value = response

        self.vehicle._read_sensor("engine_rpm")

        self.assertEqual(
            self.vehicle.health.statistics()[
                "failed_requests"
            ],
            1,
        )

    def test_voltage_excluded_from_ecu_health(self):
        self.set_response(14.4, "volt")
        self.vehicle._read_sensor("battery_voltage")

        stats = self.vehicle.health.statistics()

        self.assertEqual(stats["successful_requests"], 0)
        self.assertEqual(stats["failed_requests"], 0)

    def test_ecu_health_exception(self):
        self.connection.query.side_effect = (
            RuntimeError("Simulated serial failure")
        )

        with self.assertRaises(RuntimeError):
            self.vehicle._read_sensor("engine_rpm")

        self.assertEqual(
            self.vehicle.health.statistics()[
                "failed_requests"
            ],
            1,
        )



if __name__ == "__main__":
    unittest.main()
