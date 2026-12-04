"""Automated tests for the JeepOS graphical application loop."""

import unittest

from types import SimpleNamespace
from unittest.mock import Mock, MagicMock, patch

import pygame

from src.main import run_graphics, parse_arguments
from src.display.theme import DAY, NIGHT
from src.obd.health import ConnectionState
from src.obd.telemetry import VehicleTelemetry


class TestGraphicsLoop(unittest.TestCase):

    def setUp(self):

        with patch("sys.argv", [
            "JeepOS",
            "--display", "graphics",
        ]):
            self.args = parse_arguments()

        self.vehicle = Mock()
        self.vehicle.state.return_value = (
            ConnectionState.CONNECTED
        )
        self.telemetry = VehicleTelemetry.empty()
        self.vehicle.read.return_value = self.telemetry

        self.display = MagicMock()
        self.display.__enter__.return_value = self.display
        self.display.__exit__.return_value = False
        self.display.tick.return_value = 0.033
        self.display.get_fps.return_value = 30.0
        self.display.information.return_value = {}

        self.dashboard = Mock()
        self.dashboard.theme = NIGHT

        def set_theme(theme):
            self.dashboard.theme = theme

        self.dashboard.set_theme.side_effect = set_theme

        self.display_factory = self.start_patch(
            "src.display.graphics.GraphicsDisplay",
            return_value=self.display,
        )

        self.dashboard_factory = self.start_patch(
            "src.display.dashboard.GraphicalDashboard",
            return_value=self.dashboard,
        )

        self.events = self.start_patch(
            "pygame.event.get"
        )

    def start_patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    @staticmethod
    def key_event(key):
        return SimpleNamespace(
            type=pygame.KEYDOWN,
            key=key,
        )

    @staticmethod
    def quit_event():
        return SimpleNamespace(type=pygame.QUIT)

    def run_frames(self, count):
        self.events.side_effect = (
            [[] for _ in range(count)]
            + [[self.quit_event()]]
        )

        run_graphics(self.vehicle, self.args)

    def test_escape_exit(self):
        self.events.return_value = [
            self.key_event(pygame.K_ESCAPE)
        ]

        run_graphics(self.vehicle, self.args)

        self.display.present.assert_not_called()
        self.display.__exit__.assert_called_once()

    def test_quit_exit(self):
        self.events.return_value = [
            self.quit_event()
        ]

        run_graphics(self.vehicle, self.args)

        self.display.present.assert_not_called()
        self.display.__exit__.assert_called_once()

    def test_frame_rendering(self):
        self.run_frames(5)

        self.assertEqual(
            self.dashboard.update.call_count, 5
        )
        self.assertEqual(
            self.dashboard.draw.call_count, 5
        )
        self.assertEqual(
            self.display.present.call_count, 5
        )
        self.assertEqual(
            self.display.tick.call_count, 5
        )

    def test_theme_toggle(self):
        self.events.side_effect = [
            [self.key_event(pygame.K_t)],
            [self.quit_event()],
        ]

        run_graphics(self.vehicle, self.args)

        self.dashboard.set_theme.assert_called_once_with(
            DAY
        )

    def test_theme_toggle_twice(self):
        self.events.side_effect = [
            [self.key_event(pygame.K_t)],
            [self.key_event(pygame.K_t)],
            [self.quit_event()],
        ]

        run_graphics(self.vehicle, self.args)

        self.assertEqual(
            self.dashboard.theme, NIGHT
        )
        self.assertEqual(
            self.dashboard.set_theme.call_count, 2
        )

    def test_initial_day_theme(self):
        self.args.theme = "day"

        self.run_frames(1)

        self.dashboard_factory.assert_called_once_with(
            theme=DAY
        )

    def test_fps_hidden(self):
        self.args.show_fps = False

        self.run_frames(1)

        self.dashboard.draw.assert_called_once_with(
            self.display.canvas,
            fps=None,
        )

    def test_fps_visible(self):
        self.args.show_fps = True

        self.run_frames(1)

        self.dashboard.draw.assert_called_once_with(
            self.display.canvas,
            fps=30.0,
        )

    def test_fps_toggle(self):
        self.events.side_effect = [
            [self.key_event(pygame.K_f)],
            [self.key_event(pygame.K_f)],
            [self.quit_event()],
        ]

        run_graphics(self.vehicle, self.args)

        calls = self.dashboard.draw.call_args_list

        self.assertEqual(
            calls[0].kwargs["fps"], 30.0
        )
        self.assertIsNone(
            calls[1].kwargs["fps"]
        )

    def test_unknown_key(self):
        self.events.side_effect = [
            [self.key_event(pygame.K_SPACE)],
            [self.quit_event()],
        ]

        run_graphics(self.vehicle, self.args)

        self.display.present.assert_called_once()
        self.dashboard.set_theme.assert_not_called()

    def test_display_configuration(self):
        self.args.width = 640
        self.args.height = 480
        self.args.fps = 25
        self.args.driver = "dummy"

        self.run_frames(1)

        self.display_factory.assert_called_once_with(
            width=640,
            height=480,
            fps=25,
            driver="dummy",
        )

    def test_frame_duration(self):
        self.display.tick.return_value = 0.040

        self.run_frames(3)

        calls = self.dashboard.update.call_args_list

        self.assertAlmostEqual(
            calls[0].args[1], 1 / self.args.fps
        )
        self.assertAlmostEqual(
            calls[1].args[1], 0.040
        )
        self.assertAlmostEqual(
            calls[2].args[1], 0.040
        )

    def test_telemetry_snapshot_reuse(self):

        with patch(
            "src.main.time.monotonic",
            return_value=100.0,
        ):
            self.run_frames(10)

        self.vehicle.read.assert_called_once()

        self.assertEqual(
            self.dashboard.update.call_count, 10
        )

    def test_telemetry_snapshot_refresh(self):
        self.args.interval = 0.25

        with patch(
            "src.main.time.monotonic",
            side_effect=[
                100.0,
                100.0,
                100.1,
                100.2,
                100.3,
                100.3,
            ],
        ):
            self.run_frames(4)

        self.assertEqual(
            self.vehicle.read.call_count, 2
        )

        self.assertEqual(
            self.dashboard.update.call_count, 4
        )

    def test_connection_state_forwarding(self):
        self.vehicle.state.return_value = (
            ConnectionState.RECONNECTING
        )

        self.run_frames(1)

        self.dashboard.update.assert_called_once_with(
            self.telemetry,
            1 / self.args.fps,
            source="SIMULATOR",
            connection_state=ConnectionState.RECONNECTING,
        )

    def test_connection_state_changes(self):
        self.vehicle.state.side_effect = [
            ConnectionState.CONNECTING,
            ConnectionState.CONNECTED,
            ConnectionState.DEGRADED,
            ConnectionState.RECONNECTING,
        ]

        self.run_frames(4)

        states = [
            call.kwargs["connection_state"]
            for call in self.dashboard.update.call_args_list
        ]

        self.assertEqual(states, [
            ConnectionState.CONNECTING,
            ConnectionState.CONNECTED,
            ConnectionState.DEGRADED,
            ConnectionState.RECONNECTING,
        ])

    def test_source_normalization(self):
        self.args.source = "mock"

        self.run_frames(1)

        self.assertEqual(
            self.dashboard.update.call_args.kwargs[
                "source"
            ],
            "MOCK",
        )

    def test_rendering_exception_cleanup(self):
        self.events.return_value = []

        self.dashboard.draw.side_effect = (
            RuntimeError("Rendering failed")
        )

        with self.assertRaises(RuntimeError):
            run_graphics(self.vehicle, self.args)

        self.display.__exit__.assert_called_once()

    def test_telemetry_exception_cleanup(self):
        self.events.return_value = []

        self.vehicle.read.side_effect = (
            RuntimeError("Telemetry failed")
        )

        with self.assertRaises(RuntimeError):
            run_graphics(self.vehicle, self.args)

        self.display.__exit__.assert_called_once()

    def test_keyboard_interrupt_cleanup(self):
        self.events.side_effect = KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            run_graphics(self.vehicle, self.args)

        self.display.__exit__.assert_called_once()

    def test_display_initialization_failure(self):
        self.display.__enter__.side_effect = (
            RuntimeError("Display initialization failed")
        )

        with self.assertRaises(RuntimeError):
            run_graphics(self.vehicle, self.args)

        self.dashboard_factory.assert_not_called()
        self.vehicle.read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
