import unittest

from unittest.mock import patch

from rich.console import Console

from src.main import parse_arguments, create_vehicle, render_dashboard
from src.display.terminal import TerminalDashboard
from src.obd.simulator import SimulatedVehicle
from src.obd.mock_vehicle import MockVehicle
from src.obd.supervisor import ConnectionSupervisor
from src.obd.health import ConnectionState
from src.obd.telemetry import VehicleTelemetry


class TestApplication(unittest.TestCase):

    def arguments(self, *args):
        with patch("sys.argv", ["JeepOS", *args]):
            return parse_arguments()

    def test_default_source(self):
        args = self.arguments()
        self.assertEqual(args.source, "simulator")

    def test_simulator_source(self):
        vehicle = create_vehicle(
            self.arguments("--source", "simulator")
        )

        self.assertIsInstance(vehicle, SimulatedVehicle)

    def test_mock_source(self):
        vehicle = create_vehicle(
            self.arguments("--source", "mock")
        )

        self.assertIsInstance(vehicle, MockVehicle)

    def test_obd_source(self):
        vehicle = create_vehicle(
            self.arguments("--source", "obd")
        )

        self.assertIsInstance(vehicle, ConnectionSupervisor)

    def test_mock_engine_off(self):
        vehicle = create_vehicle(
            self.arguments("--source", "mock", "--engine-off")
        )

        self.assertFalse(vehicle.reader.engine_running)

    def test_mock_failure_rate(self):
        vehicle = create_vehicle(
            self.arguments("--source", "mock", "--failure-rate", "0.25")
        )

        self.assertEqual(vehicle.reader.failure_rate, 0.25)

    def test_mock_lifecycle(self):
        vehicle = MockVehicle(simulate_latency=False)
        self.addCleanup(vehicle.disconnect)

        self.assertTrue(vehicle.connect())
        self.assertTrue(vehicle.poller.is_running())

        vehicle.disconnect()

        self.assertFalse(vehicle.poller.is_running())

    def test_empty_dashboard(self):
        dashboard = TerminalDashboard()

        panel = dashboard.render(
            VehicleTelemetry.empty(),
            source="OBD",
            connection_state=ConnectionState.RECONNECTING,
        )

        console = Console(width=120)

        with console.capture() as capture:
            console.print(panel)

        output = capture.get()

        self.assertIn("RECONNECTING", output)
        self.assertIn("UNAVAILABLE", output)

    def test_simulator_dashboard(self):
        vehicle = SimulatedVehicle()
        self.addCleanup(vehicle.disconnect)

        vehicle.connect()

        panel = render_dashboard(
            TerminalDashboard(),
            vehicle,
            "SIMULATOR",
        )

        console = Console(width=120)

        with console.capture() as capture:
            console.print(panel)

        output = capture.get()

        self.assertIn("CONNECTED", output)
        self.assertIn("Engine Speed", output)
        self.assertIn("SIMULATOR", output)

    def test_stale_disconnected_reading(self):
        telemetry = VehicleTelemetry.empty()
        telemetry.engine_rpm = 1056

        panel = TerminalDashboard().render(
            telemetry,
            source="OBD",
            connection_state=ConnectionState.RECONNECTING,
        )

        console = Console(width=120)

        with console.capture() as capture:
            console.print(panel)

        self.assertIn("STALE", capture.get())


if __name__ == "__main__":
    unittest.main()
