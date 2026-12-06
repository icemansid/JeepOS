"""Offline diagnostic presentation and rendering tests."""

import unittest

from datetime import timedelta
from io import StringIO

import pygame

from rich.console import Console

from src.display.dashboard import GraphicalDashboard
from src.display.diagnostic_view import (
    diagnostic_rows,
    has_diagnostics,
)
from src.display.terminal import TerminalDashboard
from src.obd.cache import TelemetryCache
from src.obd.health import ConnectionState
from src.obd.profiles import get_polling_profile
from src.obd.simulator import SimulatedVehicle
from src.obd.telemetry import VehicleTelemetry


def simulated_snapshot(running=True):

    vehicle = SimulatedVehicle(
        engine_running=running,
        polling_profile="diagnostics",
    )

    vehicle.connect()

    try:
        return vehicle.read()
    finally:
        vehicle.disconnect()


def summary_dict(snapshot, state=ConnectionState.CONNECTED):

    summary, monitors = diagnostic_rows(
        snapshot, state
    )

    return {
        row.label: row
        for row in summary
    }, monitors


class TestDiagnosticPresentation(unittest.TestCase):

    def test_standard_data_has_no_diagnostics(self):
        self.assertFalse(
            has_diagnostics(VehicleTelemetry.empty())
        )

    def test_simulated_ecu_status(self):

        snapshot = simulated_snapshot()

        self.assertTrue(has_diagnostics(snapshot))

        summary, monitors = summary_dict(snapshot)

        self.assertEqual(
            summary["Check-engine light"].value,
            "OFF",
        )

        self.assertEqual(
            summary["Reported DTC count"].value,
            "0",
        )

        self.assertEqual(
            summary["Readiness"].value,
            "6/7 complete",
        )

        self.assertTrue(
            any(row.value == "Incomplete" for row in monitors)
        )

    def test_engine_off_fuel_status(self):

        summary, _ = summary_dict(
            simulated_snapshot(False)
        )

        self.assertEqual(
            summary["Fuel system 1"].status,
            "unavailable",
        )

    def test_missing_ecu_status(self):

        summary, _ = summary_dict(
            VehicleTelemetry.empty()
        )

        self.assertEqual(
            summary["Check-engine light"].status,
            "unavailable",
        )

    def test_stale_ecu_status(self):

        snapshot = simulated_snapshot()

        snapshot.sensors["ecu_status"].timestamp -= (
            timedelta(seconds=31)
        )

        summary, monitors = summary_dict(snapshot)

        self.assertEqual(
            summary["Check-engine light"].display_text,
            "STALE",
        )

        self.assertEqual(len(monitors), 1)

    def test_adapter_only_never_displays_fresh_ecu_data(self):

        summary, _ = summary_dict(
            simulated_snapshot(),
            ConnectionState.ADAPTER_ONLY,
        )

        self.assertEqual(
            summary["Check-engine light"].status,
            "stale",
        )

    def test_unsupported_sensor(self):

        cache = TelemetryCache(
            get_polling_profile("diagnostics")
        )

        cache.set_supported(
            "long_fuel_trim_2_pct", False
        )

        summary, _ = summary_dict(cache.snapshot())

        self.assertEqual(
            summary["LTFT Bank 2"].display_text,
            "UNSUPPORTED",
        )

    def test_signed_fuel_trim(self):

        cache = TelemetryCache(
            get_polling_profile("diagnostics")
        )

        cache.update(
            "short_fuel_trim_1_pct", -3.125
        )

        summary, _ = summary_dict(cache.snapshot())

        self.assertEqual(
            summary["STFT Bank 1"].value,
            "-3.1%",
        )

    def test_terminal_diagnostic_rendering(self):

        output = StringIO()

        console = Console(
            file=output,
            width=100,
            height=50,
        )

        dashboard = TerminalDashboard()

        console.print(
            dashboard.render(
                simulated_snapshot(),
                source="SIMULATOR",
            )
        )

        result = output.getvalue()

        self.assertIn("JeepOS Diagnostics", result)
        self.assertIn("STFT Bank 1", result)
        self.assertIn("Incomplete", result)


class TestGraphicalDiagnostics(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    def test_page_toggle_requires_diagnostics(self):

        dashboard = GraphicalDashboard()

        self.assertFalse(
            dashboard.toggle_diagnostics()
        )

        dashboard.diagnostics_enabled = True

        self.assertTrue(
            dashboard.toggle_diagnostics()
        )

        self.assertFalse(
            dashboard.toggle_diagnostics()
        )

    def test_graphical_rendering(self):

        dashboard = GraphicalDashboard()

        dashboard.diagnostics_enabled = True

        dashboard.update(
            simulated_snapshot(),
            1 / 30,
            source="SIMULATOR",
        )

        target = pygame.Surface((640, 480))

        dashboard.draw(target)

        standard = pygame.image.tobytes(target, "RGB")

        dashboard.toggle_diagnostics()
        dashboard.draw(target)

        diagnostics = pygame.image.tobytes(target, "RGB")

        self.assertNotEqual(standard, diagnostics)


if __name__ == "__main__":
    unittest.main()
