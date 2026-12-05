"""Tests for JeepOS application integration."""

import io
import unittest

from contextlib import redirect_stderr
from unittest.mock import Mock, patch

from src.main import (
    parse_arguments,
    get_connection_state,
    main,
)
from src.obd.health import ConnectionState


class TestApplicationArguments(unittest.TestCase):

    def arguments(self, *args):
        with patch("sys.argv", ["JeepOS", *args]):
            return parse_arguments()

    def assert_invalid(self, *args):
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as result:
                self.arguments(*args)

        self.assertEqual(result.exception.code, 2)

    def test_default_display(self):
        self.assertEqual(
            self.arguments().display, "terminal"
        )

    def test_graphics_display(self):
        self.assertEqual(
            self.arguments(
                "--display", "graphics"
            ).display,
            "graphics",
        )

    def test_default_theme(self):
        self.assertEqual(
            self.arguments().theme, "night"
        )

    def test_day_theme(self):
        self.assertEqual(
            self.arguments("--theme", "day").theme,
            "day",
        )

    def test_default_resolution(self):
        args = self.arguments()
        self.assertEqual(
            (args.width, args.height),
            (1024, 768),
        )

    def test_custom_resolution(self):
        args = self.arguments(
            "--width", "640",
            "--height", "480",
        )

        self.assertEqual(
            (args.width, args.height),
            (640, 480),
        )

    def test_default_fps(self):
        self.assertEqual(
            self.arguments().fps, 30
        )

    def test_custom_fps(self):
        self.assertEqual(
            self.arguments("--fps", "60").fps,
            60,
        )

    def test_default_driver(self):
        self.assertEqual(
            self.arguments().driver, "kmsdrm"
        )

    def test_dummy_driver(self):
        self.assertEqual(
            self.arguments(
                "--driver", "dummy"
            ).driver,
            "dummy",
        )

    def test_fps_hidden_by_default(self):
        self.assertFalse(
            self.arguments().show_fps
        )

    def test_show_fps(self):
        self.assertTrue(
            self.arguments("--show-fps").show_fps
        )

    def test_invalid_display(self):
        self.assert_invalid("--display", "invalid")

    def test_invalid_theme(self):
        self.assert_invalid("--theme", "invalid")

    def test_invalid_width(self):
        for value in ("0", "-1", "4097"):
            with self.subTest(value=value):
                self.assert_invalid("--width", value)

    def test_invalid_height(self):
        for value in ("0", "-1", "4097"):
            with self.subTest(value=value):
                self.assert_invalid("--height", value)

    def test_invalid_fps(self):
        for value in ("0", "-1", "121"):
            with self.subTest(value=value):
                self.assert_invalid("--fps", value)

    def test_empty_driver(self):
        self.assert_invalid("--driver", "")

    def test_whitespace_driver(self):
        self.assert_invalid("--driver", "   ")

    def test_invalid_interval(self):
        self.assert_invalid("--interval", "0")

    def test_invalid_failure_rate(self):
        self.assert_invalid("--failure-rate", "1.5")

    def test_invalid_timeout(self):
        self.assert_invalid("--timeout", "0")

    def test_invalid_reconnect_interval(self):
        self.assert_invalid(
            "--reconnect-interval", "0"
        )

    def test_invalid_baudrate(self):
        self.assert_invalid("--baudrate", "0")

    def test_obd_engine_off_rejected(self):
        self.assert_invalid(
            "--source", "obd", "--engine-off"
        )

    def test_complete_graphics_configuration(self):
        args = self.arguments(
            "--source", "mock",
            "--display", "graphics",
            "--theme", "day",
            "--width", "640",
            "--height", "480",
            "--fps", "30",
            "--driver", "dummy",
            "--show-fps",
            "--interval", "0.5",
        )

        self.assertEqual(args.source, "mock")
        self.assertEqual(args.display, "graphics")
        self.assertEqual(args.theme, "day")
        self.assertEqual(args.width, 640)
        self.assertEqual(args.height, 480)
        self.assertEqual(args.fps, 30)
        self.assertEqual(args.driver, "dummy")
        self.assertTrue(args.show_fps)
        self.assertEqual(args.interval, 0.5)


class TestConnectionState(unittest.TestCase):

    def test_all_explicit_states(self):
        vehicle = Mock()

        for state in ConnectionState:
            with self.subTest(state=state):
                vehicle.state.return_value = state

                self.assertEqual(
                    get_connection_state(vehicle),
                    state,
                )

    def test_string_state(self):
        vehicle = Mock()
        vehicle.state.return_value = "connected"

        self.assertEqual(
            get_connection_state(vehicle),
            ConnectionState.CONNECTED,
        )

    def test_connected_without_state_method(self):
        vehicle = Mock(spec=["is_connected"])
        vehicle.is_connected.return_value = True

        self.assertEqual(
            get_connection_state(vehicle),
            ConnectionState.CONNECTED,
        )

    def test_disconnected_without_state_method(self):
        vehicle = Mock(spec=["is_connected"])
        vehicle.is_connected.return_value = False

        self.assertEqual(
            get_connection_state(vehicle),
            ConnectionState.DISCONNECTED,
        )


class TestApplicationLifecycle(unittest.TestCase):

    def setUp(self):
        self.vehicle = Mock()
        self.vehicle.connect.return_value = True

        self.factory = self.start_patch(
            "src.main.create_vehicle",
            return_value=self.vehicle,
        )

        self.terminal = self.start_patch(
            "src.main.run_terminal"
        )

        self.graphics = self.start_patch(
            "src.main.run_graphics"
        )

        self.start_patch("src.main.Console")
        self.start_patch("src.main.logging")
        self.logging_config = self.start_patch(
            "src.main.configure_logging",
            return_value="jeepos.log",
        )

    def start_patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def run_application(self, *args):
        with patch("sys.argv", ["JeepOS", *args]):
            return main()

    def test_terminal_dispatch(self):
        result = self.run_application()

        self.assertEqual(result, 0)
        self.terminal.assert_called_once()
        self.graphics.assert_not_called()
        self.vehicle.connect.assert_called_once()
        self.vehicle.disconnect.assert_called_once()

    def test_graphics_dispatch(self):
        result = self.run_application(
            "--display", "graphics"
        )

        self.assertEqual(result, 0)
        self.graphics.assert_called_once()
        self.terminal.assert_not_called()
        self.vehicle.disconnect.assert_called_once()

    def test_graphics_arguments_forwarded(self):
        self.run_application(
            "--display", "graphics",
            "--theme", "day",
            "--width", "640",
            "--height", "480",
        )

        vehicle, args = self.graphics.call_args.args

        self.assertIs(vehicle, self.vehicle)
        self.assertEqual(args.theme, "day")
        self.assertEqual(args.width, 640)
        self.assertEqual(args.height, 480)

    def test_connection_failure(self):
        self.vehicle.connect.return_value = False

        result = self.run_application()

        self.assertEqual(result, 1)
        self.terminal.assert_not_called()
        self.graphics.assert_not_called()
        self.vehicle.disconnect.assert_called_once()

    def test_connection_exception(self):
        self.vehicle.connect.side_effect = (
            RuntimeError("Connection failed")
        )

        self.assertEqual(
            self.run_application(), 1
        )

        self.vehicle.disconnect.assert_called_once()

    def test_terminal_keyboard_interrupt(self):
        self.terminal.side_effect = KeyboardInterrupt

        self.assertEqual(
            self.run_application(), 0
        )

        self.vehicle.disconnect.assert_called_once()

    def test_graphics_keyboard_interrupt(self):
        self.graphics.side_effect = KeyboardInterrupt

        self.assertEqual(
            self.run_application(
                "--display", "graphics"
            ),
            0,
        )

        self.vehicle.disconnect.assert_called_once()

    def test_graphics_exception(self):
        self.graphics.side_effect = (
            RuntimeError("Display failed")
        )

        self.assertEqual(
            self.run_application(
                "--display", "graphics"
            ),
            1,
        )

        self.vehicle.disconnect.assert_called_once()

    def test_terminal_exception(self):
        self.terminal.side_effect = (
            RuntimeError("Terminal failed")
        )

        self.assertEqual(
            self.run_application(), 1
        )

        self.vehicle.disconnect.assert_called_once()

    def test_disconnect_failure(self):
        self.vehicle.disconnect.side_effect = (
            RuntimeError("Cleanup failed")
        )

        self.assertEqual(
            self.run_application(), 1
        )

    def test_logging_io_failure(self):
        self.logging_config.side_effect = (
            OSError("Cannot open log file")
        )

        self.assertEqual(
            self.run_application(), 1
        )

        self.factory.assert_not_called()

    def test_logging_configuration_failure(self):
        self.logging_config.side_effect = (
            ValueError("Invalid log configuration")
        )

        self.assertEqual(
            self.run_application(), 1
        )

        self.factory.assert_not_called()

    def test_debug_logging_forwarded(self):
        self.assertEqual(
            self.run_application("--debug"), 0
        )

        self.logging_config.assert_called_once_with(
            debug=True
        )

    def test_factory_failure(self):
        self.factory.side_effect = (
            RuntimeError("Factory failed")
        )

        self.assertEqual(
            self.run_application(), 1
        )

        self.vehicle.disconnect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
