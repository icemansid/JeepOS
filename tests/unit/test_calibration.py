"""Throttle calibration and dashboard regression tests."""

import unittest

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from src.display.calibration import ThrottleCalibration
from src.display.dashboard import GraphicalDashboard
from src.display.terminal import TerminalDashboard
from src.obd.health import ConnectionState
from src.obd.telemetry import SensorStatus, VehicleTelemetry


def pct(raw):
    return raw * 100 / 255


class TestThrottleCalibration(unittest.TestCase):

    def setUp(self):
        self.calibration = ThrottleCalibration()

    def test_closed_throttle(self):
        self.assertAlmostEqual(
            self.calibration.normalize(pct(30)),
            0.0,
        )

    def test_open_throttle(self):
        self.assertAlmostEqual(
            self.calibration.normalize(pct(190)),
            100.0,
        )

    def test_midpoint(self):
        self.assertAlmostEqual(
            self.calibration.normalize(pct(110)),
            50.0,
        )

    def test_quarter_throttle(self):
        self.assertAlmostEqual(
            self.calibration.normalize(pct(70)),
            25.0,
        )

    def test_three_quarter_throttle(self):
        self.assertAlmostEqual(
            self.calibration.normalize(pct(150)),
            75.0,
        )

    def test_below_closed(self):
        self.assertEqual(
            self.calibration.normalize(pct(20)),
            0.0,
        )

    def test_above_open(self):
        self.assertEqual(
            self.calibration.normalize(pct(210)),
            100.0,
        )

    def test_missing_value(self):
        self.assertIsNone(
            self.calibration.normalize(None)
        )

    def test_nonfinite_values(self):
        for value in (
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            with self.subTest(value=value):
                self.assertIsNone(
                    self.calibration.normalize(value)
                )

    def test_invalid_endpoints(self):
        for closed, opened in (
            (190, 30),
            (30, 30),
            (-1, 190),
            (30, 256),
        ):
            with self.subTest(
                closed=closed,
                opened=opened,
            ):
                with self.assertRaises(ValueError):
                    ThrottleCalibration(closed, opened)

    def test_environment_configuration(self):
        with patch.dict(
            "os.environ",
            {
                "JEEPOS_THROTTLE_CLOSED_RAW": "20",
                "JEEPOS_THROTTLE_OPEN_RAW": "220",
            },
        ):
            calibration = (
                ThrottleCalibration.from_environment()
            )

            self.assertEqual(calibration.closed_raw, 20)
            self.assertEqual(calibration.open_raw, 220)

            self.assertAlmostEqual(
                calibration.normalize(pct(120)),
                50.0,
            )

    def test_invalid_environment_configuration(self):
        with patch.dict(
            "os.environ",
            {"JEEPOS_THROTTLE_CLOSED_RAW": "invalid"},
        ):
            with self.assertRaises(ValueError):
                ThrottleCalibration.from_environment()

    def test_identity_calibration(self):
        calibration = ThrottleCalibration(0, 255)

        self.assertAlmostEqual(
            calibration.normalize(42.5),
            42.5,
        )

    def test_other_sensors_unchanged(self):
        self.assertEqual(
            self.calibration.display_value(
                "engine_load_pct", 25.0, "OBD"
            ),
            25.0,
        )

    def test_simulator_and_mock_unchanged(self):
        for source in ("SIMULATOR", "MOCK", "UNKNOWN"):
            with self.subTest(source=source):
                self.assertEqual(
                    self.calibration.display_value(
                        "throttle_position_pct",
                        50.0,
                        source,
                    ),
                    50.0,
                )

    def test_physical_obd_source(self):
        self.assertAlmostEqual(
            self.calibration.display_value(
                "throttle_position_pct",
                pct(110),
                "obd",
            ),
            50.0,
        )


class TestDashboardThrottleCalibration(unittest.TestCase):

    def setUp(self):
        self.raw = pct(110)

        self.telemetry = VehicleTelemetry(
            timestamp=datetime.now(timezone.utc),
            throttle_position_pct=self.raw,
        )

        self.graph = GraphicalDashboard.__new__(
            GraphicalDashboard
        )

        self.graph.throttle_calibration = (
            ThrottleCalibration()
        )

        self.graph.source = "OBD"
        self.graph.connection_state = (
            ConnectionState.CONNECTED
        )

        self.terminal = TerminalDashboard()
        self.terminal.throttle_calibration = (
            ThrottleCalibration()
        )

    def test_graphical_calibration(self):
        value, status = self.graph.sensor_reading(
            self.telemetry,
            "throttle_position_pct",
        )

        self.assertAlmostEqual(value, 50.0)
        self.assertEqual(status, SensorStatus.FRESH)

        self.assertEqual(
            self.telemetry.throttle_position_pct,
            self.raw,
        )

    def test_graphical_stale_preserved(self):
        self.telemetry.sensors[
            "throttle_position_pct"
        ] = SimpleNamespace(
            value=self.raw,
            status=lambda *_: SensorStatus.STALE,
        )

        value, status = self.graph.sensor_reading(
            self.telemetry,
            "throttle_position_pct",
        )

        self.assertAlmostEqual(value, 50.0)
        self.assertEqual(status, SensorStatus.STALE)

    def test_graphical_missing_preserved(self):
        self.telemetry.throttle_position_pct = None

        value, status = self.graph.sensor_reading(
            self.telemetry,
            "throttle_position_pct",
        )

        self.assertIsNone(value)
        self.assertEqual(
            status,
            SensorStatus.UNAVAILABLE,
        )

    def test_graphical_simulator_unchanged(self):
        self.graph.source = "SIMULATOR"

        value, status = self.graph.sensor_reading(
            self.telemetry,
            "throttle_position_pct",
        )

        self.assertEqual(value, self.raw)
        self.assertEqual(status, SensorStatus.FRESH)

    def terminal_throttle_value(self, source):
        with patch.object(
            self.terminal,
            "format_value",
            wraps=self.terminal.format_value,
        ) as formatter:

            self.terminal.render(
                self.telemetry,
                source=source,
                connection_state=ConnectionState.CONNECTED,
            )

            index = next(
                index
                for index, item in enumerate(
                    self.terminal.INSTRUMENTS
                )
                if item[0] == "throttle_position_pct"
            )

            return formatter.call_args_list[index].args[0]

    def test_terminal_calibration(self):
        self.assertAlmostEqual(
            self.terminal_throttle_value("OBD"),
            50.0,
        )

        self.assertEqual(
            self.telemetry.throttle_position_pct,
            self.raw,
        )

    def test_terminal_simulator_unchanged(self):
        self.assertEqual(
            self.terminal_throttle_value("SIMULATOR"),
            self.raw,
        )

    def test_terminal_missing_preserved(self):
        self.telemetry.throttle_position_pct = None

        self.assertIsNone(
            self.terminal_throttle_value("OBD")
        )


if __name__ == "__main__":
    unittest.main()
