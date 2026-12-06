"""Freeze-frame display, controller and supervisor tests."""

import unittest

from concurrent.futures import Future
from unittest.mock import MagicMock, patch

import pygame

from src import main
from src.display.freeze_frame_controller import (
    FreezeFrameController,
)
from src.display.freeze_frame_view import FreezeFramePage
from src.display.theme import DAY, NIGHT

from src.obd.freeze_frame import simulated_report
from src.obd.supervisor import ConnectionSupervisor
from src.obd.health import ConnectionState


class TestFreezeFramePage(unittest.TestCase):

    def test_all_scenarios_and_themes(self):

        page = FreezeFramePage()

        for theme in (DAY, NIGHT):

            for scenario in (
                "empty",
                "stored",
                "partial",
                "unavailable",
                "malformed",
            ):

                with self.subTest(
                    theme=theme.name,
                    scenario=scenario,
                ):

                    canvas = pygame.Surface(
                        (640, 480)
                    )

                    page.draw(
                        canvas,
                        simulated_report(scenario),
                        theme,
                    )

    def test_smaller_render_target(self):

        page = FreezeFramePage()

        page.draw(
            pygame.Surface((320, 240)),
            simulated_report("stored"),
        )

    def test_valid_measurements(self):

        report = simulated_report("stored")

        reading = next(
            item for item in report.readings
            if item.name == "engine_rpm"
        )

        self.assertEqual(
            FreezeFramePage.measurement_value(reading),
            "2150 RPM",
        )

    def test_missing_measurement(self):

        report = simulated_report("partial")

        reading = next(
            item for item in report.readings
            if item.name == "engine_rpm"
        )

        self.assertEqual(
            FreezeFramePage.measurement_value(reading),
            "--",
        )

    def test_error_measurement(self):

        report = simulated_report("partial")

        reading = next(
            item for item in report.readings
            if item.name == "coolant_temp_f"
        )

        self.assertEqual(
            FreezeFramePage.measurement_value(reading),
            "ERROR",
        )


class TestFreezeFrameController(unittest.TestCase):

    def test_open_does_not_scan(self):

        vehicle = MagicMock()

        controller = FreezeFrameController(
            vehicle,
            "obd",
        )

        controller.toggle()

        self.assertTrue(controller.active)

        self.assertEqual(
            controller.report.status,
            "not_scanned",
        )

        vehicle.request_freeze_frame.assert_not_called()

    def test_hidden_page_does_not_scan(self):

        vehicle = MagicMock()

        controller = FreezeFrameController(
            vehicle,
            "obd",
        )

        self.assertFalse(
            controller.request_scan()
        )

        vehicle.request_freeze_frame.assert_not_called()

    def test_simulator_isolation(self):

        vehicle = MagicMock()

        controller = FreezeFrameController(
            vehicle,
            "simulator",
            "stored",
        )

        controller.toggle()

        self.assertTrue(
            controller.request_scan()
        )

        self.assertEqual(
            controller.report.trigger_code,
            "P0171",
        )

        vehicle.request_freeze_frame.assert_not_called()

    def test_async_scan(self):

        vehicle = MagicMock()

        future = Future()

        vehicle.request_freeze_frame.return_value = (
            future
        )

        controller = FreezeFrameController(
            vehicle,
            "obd",
        )

        controller.toggle()
        controller.request_scan()

        self.assertEqual(
            controller.report.status,
            "scanning",
        )

        future.set_result(
            simulated_report("stored")
        )

        controller.update()

        self.assertEqual(
            controller.report.status,
            "stored",
        )

        self.assertIsNone(controller.future)

    def test_duplicate_scan(self):

        vehicle = MagicMock()

        vehicle.request_freeze_frame.return_value = (
            Future()
        )

        controller = FreezeFrameController(
            vehicle,
            "obd",
        )

        controller.toggle()

        self.assertTrue(controller.request_scan())
        self.assertFalse(controller.request_scan())

        vehicle.request_freeze_frame.assert_called_once()

    def test_failed_future(self):

        vehicle = MagicMock()

        future = Future()

        vehicle.request_freeze_frame.return_value = (
            future
        )

        controller = FreezeFrameController(
            vehicle,
            "obd",
        )

        controller.toggle()
        controller.request_scan()

        future.set_exception(
            RuntimeError("Simulated failure")
        )

        controller.update()

        self.assertEqual(
            controller.report.status,
            "error",
        )


class TestSupervisorFreezeFrameQueue(unittest.TestCase):

    def setUp(self):

        self.vehicle = MagicMock()

        self.supervisor = ConnectionSupervisor(
            self.vehicle
        )

    def connected(self):

        self.supervisor._set_state(
            ConnectionState.CONNECTED
        )

        running = patch.object(
            self.supervisor,
            "is_running",
            return_value=True,
        )

        running.start()

        self.addCleanup(running.stop)

    def test_disconnected_request_rejected(self):

        request = (
            self.supervisor.request_freeze_frame()
        )

        self.assertTrue(request.done())

        self.assertEqual(
            request.result().status,
            "unavailable",
        )

    def test_requests_coalesced(self):

        self.connected()

        first = (
            self.supervisor.request_freeze_frame()
        )

        second = (
            self.supervisor.request_freeze_frame()
        )

        self.assertIs(first, second)

    def test_supervisor_services_scan(self):

        self.connected()

        report = simulated_report("stored")

        self.vehicle.scan_freeze_frame.return_value = (
            report
        )

        request = (
            self.supervisor.request_freeze_frame()
        )

        self.supervisor._service_freeze_frame_request()

        self.assertIs(request.result(), report)

        self.vehicle.scan_freeze_frame.assert_called_once()

    def test_pending_scan_cancelled(self):

        self.connected()

        request = (
            self.supervisor.request_freeze_frame()
        )

        self.supervisor._finish_pending_freeze_frame_request()

        self.assertEqual(
            request.result().status,
            "unavailable",
        )

        self.vehicle.scan_freeze_frame.assert_not_called()

    def test_scan_rejected_after_shutdown(self):

        self.connected()

        self.supervisor._stop_event.set()

        request = (
            self.supervisor.request_freeze_frame()
        )

        self.assertEqual(
            request.result().status,
            "unavailable",
        )

    def test_scan_failure_propagates(self):

        self.connected()

        self.vehicle.scan_freeze_frame.side_effect = (
            RuntimeError("Simulated ownership failure")
        )

        request = (
            self.supervisor.request_freeze_frame()
        )

        with self.assertRaises(RuntimeError):

            self.supervisor._service_freeze_frame_request()

        self.assertEqual(
            request.result().status,
            "error",
        )


class TestFreezeFrameApplication(unittest.TestCase):

    def test_application_navigation(self):

        arguments = [
            "jeepos",
            "--source", "simulator",
            "--display", "graphics",
            "--driver", "dummy",
            "--width", "640",
            "--height", "480",
            "--theme", "day",
            "--freeze-frame-scenario", "stored",
        ]

        with patch("sys.argv", arguments):

            args = main.parse_arguments()

        vehicle = main.create_vehicle(args)

        self.assertTrue(vehicle.connect())

        self.addCleanup(vehicle.disconnect)

        rendered = []

        original = FreezeFramePage.draw

        def capture(
            page,
            target,
            report,
            theme=DAY,
        ):

            rendered.append((
                report.status,
                theme.name.lower(),
            ))

            return original(
                page,
                target,
                report,
                theme,
            )

        def key(value):

            return [
                pygame.event.Event(
                    pygame.KEYDOWN,
                    key=value,
                )
            ]

        events = iter([
            key(pygame.K_h),
            key(pygame.K_r),
            key(pygame.K_t),
            key(pygame.K_h),
            key(pygame.K_ESCAPE),
        ])

        with (
            patch(
                "pygame.event.get",
                side_effect=lambda: next(
                    events,
                    key(pygame.K_ESCAPE),
                ),
            ),
            patch.object(
                FreezeFramePage,
                "draw",
                capture,
            ),
            patch(
                "src.obd.vehicle.obd.OBD",
                side_effect=AssertionError(
                    "Unexpected adapter access"
                ),
            ) as adapter,
        ):

            main.run_graphics(vehicle, args)

            adapter.assert_not_called()

        self.assertIn(
            ("not_scanned", "day"),
            rendered,
        )

        self.assertIn(
            ("stored", "day"),
            rendered,
        )

        self.assertIn(
            ("stored", "night"),
            rendered,
        )


class TestFreezeFrameShutdown(unittest.TestCase):

    def test_active_scan_cancelled_on_shutdown(self):

        import threading
        import time

        from src.obd.freeze_frame_reader import status_report

        vehicle = MagicMock()

        vehicle.connect_adapter.return_value = True
        vehicle.is_connected.return_value = True
        vehicle.is_adapter_connected.return_value = True

        vehicle.poller.is_running.return_value = True

        vehicle.health.state.return_value = (
            ConnectionState.CONNECTED
        )

        started = threading.Event()
        scan_threads = []

        def scan(stop_requested=None):

            scan_threads.append(
                threading.get_ident()
            )

            started.set()

            deadline = time.monotonic() + 5

            while time.monotonic() < deadline:

                if stop_requested():

                    return status_report(
                        "unavailable",
                        "Scan cancelled during shutdown",
                    )

                time.sleep(0.01)

            raise RuntimeError(
                "Shutdown cancellation not received"
            )

        vehicle.scan_freeze_frame.side_effect = scan

        supervisor = ConnectionSupervisor(
            vehicle,
            monitor_interval=0.01,
            reconnect_interval=0.05,
            shutdown_timeout=8.0,
        )

        self.addCleanup(supervisor.disconnect)

        caller_thread = threading.get_ident()

        self.assertTrue(supervisor.connect())

        deadline = time.monotonic() + 3

        while time.monotonic() < deadline:

            if supervisor.state() == ConnectionState.CONNECTED:

                break

            time.sleep(0.01)

        self.assertEqual(
            supervisor.state(),
            ConnectionState.CONNECTED,
        )

        future = supervisor.request_freeze_frame()

        self.assertTrue(
            started.wait(3),
            "Supervisor did not start freeze-frame scan",
        )

        supervisor.disconnect()

        self.assertTrue(future.done())

        self.assertEqual(
            future.result().status,
            "unavailable",
        )

        self.assertFalse(
            supervisor.is_running()
        )

        self.assertEqual(len(scan_threads), 1)

        self.assertNotEqual(
            scan_threads[0],
            caller_thread,
        )


if __name__ == "__main__":
    unittest.main()
