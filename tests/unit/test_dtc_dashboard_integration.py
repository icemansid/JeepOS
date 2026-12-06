"""Offline trouble-code integration with the graphical application."""

import os
import unittest

from unittest.mock import MagicMock, patch

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from src import main
from src.display.dashboard import GraphicalDashboard
from src.display.trouble_code_view import TroubleCodePage
from src.obd.supervisor import ConnectionSupervisor


class TestDTCDashboardIntegration(unittest.TestCase):

    def test_graphical_navigation_and_scan(self):

        arguments = [
            "jeepos",
            "--source", "simulator",
            "--display", "graphics",
            "--driver", "dummy",
            "--width", "640",
            "--height", "480",
            "--theme", "day",
            "--polling-profile", "diagnostics",
            "--dtc-scenario", "mixed",
        ]

        with patch("sys.argv", arguments):
            args = main.parse_arguments()

        vehicle = main.create_vehicle(args)
        self.assertTrue(vehicle.connect())
        self.addCleanup(vehicle.disconnect)

        frames = []
        normal_frames = []

        original_dtc_draw = TroubleCodePage.draw
        original_dashboard_draw = GraphicalDashboard.draw

        def capture_dtc_draw(page, *args, **kwargs):

            frames.append(
                (
                    page.report,
                    page.theme.name.lower(),
                )
            )

            return original_dtc_draw(
                page, *args, **kwargs
            )

        def capture_dashboard_draw(
            dashboard, *args, **kwargs
        ):

            normal_frames.append(
                dashboard.theme.name.lower()
            )

            return original_dashboard_draw(
                dashboard, *args, **kwargs
            )

        def key_event(key):

            return [
                pygame.event.Event(
                    pygame.KEYDOWN,
                    key=key,
                )
            ]

        event_batches = iter([
            key_event(pygame.K_c),
            key_event(pygame.K_r),
            key_event(pygame.K_t),
            key_event(pygame.K_RIGHT),
            key_event(pygame.K_LEFT),
            key_event(pygame.K_c),
            key_event(pygame.K_d),
            key_event(pygame.K_ESCAPE),
        ])

        def next_events():

            return next(
                event_batches,
                key_event(pygame.K_ESCAPE),
            )

        with (
            patch(
                "pygame.event.get",
                side_effect=next_events,
            ),
            patch.object(
                TroubleCodePage,
                "draw",
                capture_dtc_draw,
            ),
            patch.object(
                GraphicalDashboard,
                "draw",
                capture_dashboard_draw,
            ),
            patch(
                "src.obd.vehicle.obd.OBD",
                side_effect=AssertionError(
                    "Unexpected physical adapter access"
                ),
            ) as adapter,
        ):

            main.run_graphics(vehicle, args)

            adapter.assert_not_called()

        self.assertGreaterEqual(len(frames), 3)

        initial_report = frames[0][0]
        scanned_reports = [
            report
            for report, theme in frames[1:]
            if report.stored.codes
            and report.pending.codes
        ]

        self.assertIsNone(initial_report.stored.codes)
        self.assertIsNone(initial_report.pending.codes)

        self.assertTrue(scanned_reports)

        report = scanned_reports[-1]

        self.assertEqual(
            report.stored.codes[0].code,
            "P0171",
        )

        self.assertEqual(
            report.pending.codes[0].code,
            "P0301",
        )

        self.assertIn(
            "day",
            [theme for report, theme in frames],
        )

        self.assertIn(
            "night",
            [theme for report, theme in frames],
        )

        self.assertGreaterEqual(len(normal_frames), 1)


class TestDTCRecoveryIntegration(unittest.TestCase):

    def test_pending_scan_cancelled_before_disconnect(self):

        vehicle = MagicMock()
        supervisor = ConnectionSupervisor(vehicle)

        operations = []

        vehicle.disconnect.side_effect = (
            lambda: operations.append("disconnect")
        )

        vehicle.invalidate_transport_readings.side_effect = (
            lambda: operations.append("invalidate")
        )

        with patch.object(
            supervisor,
            "_finish_pending_dtc_request",
            side_effect=lambda: operations.append(
                "cancel_scan"
            ),
        ):

            supervisor._release_transport()

        self.assertEqual(
            operations,
            [
                "cancel_scan",
                "disconnect",
                "invalidate",
            ],
        )


if __name__ == "__main__":
    unittest.main()
