"""Tests for exclusive on-demand diagnostic scan ownership."""

import threading
import time
import unittest

from concurrent.futures import Future
from unittest.mock import MagicMock, patch

from src.obd.health import ConnectionState
from src.obd.supervisor import ConnectionSupervisor
from src.obd.trouble_codes import simulated_report
from src.obd.vehicle import OBDVehicle

from src.display.trouble_code_controller import (
    TroubleCodeController,
)


class TestVehicleScanOwnership(unittest.TestCase):

    def setUp(self):

        self.vehicle = OBDVehicle()

        self.vehicle.poller = MagicMock()
        self.vehicle.poller.is_running.return_value = True
        self.vehicle.poller.stop.return_value = True

        self.vehicle._connection = MagicMock()

        self.connected = patch.object(
            self.vehicle,
            "is_connected",
            return_value=True,
        )

        self.connected_mock = self.connected.start()

        self.addCleanup(self.connected.stop)

    def test_polling_stopped_before_scan(self):

        operations = []

        report = simulated_report("clear")

        self.vehicle.poller.stop.side_effect = (
            lambda **kwargs: operations.append("stop") or True
        )

        self.vehicle.poller.start.side_effect = (
            lambda: operations.append("start")
        )

        def scan(connection):

            operations.append("scan")

            self.assertIs(
                connection,
                self.vehicle._connection,
            )

            return report

        with patch(
            "src.obd.vehicle.read_trouble_codes",
            side_effect=scan,
        ):

            result = self.vehicle.scan_trouble_codes()

        self.assertEqual(
            operations,
            ["stop", "scan", "start"],
        )

        self.assertIs(result, report)

    def test_scan_blocked_if_poller_cannot_stop(self):

        self.vehicle.poller.stop.return_value = False

        with patch(
            "src.obd.vehicle.read_trouble_codes"
        ) as scan:

            with self.assertRaises(RuntimeError):

                self.vehicle.scan_trouble_codes()

            scan.assert_not_called()

        self.vehicle.poller.start.assert_not_called()

    def test_polling_restarted_after_scan_exception(self):

        with patch(
            "src.obd.vehicle.read_trouble_codes",
            side_effect=RuntimeError("Test failure"),
        ):

            with self.assertRaises(RuntimeError):

                self.vehicle.scan_trouble_codes()

        self.vehicle.poller.start.assert_called_once()

    def test_disconnected_ecu_blocks_scan(self):

        self.connected_mock.return_value = False

        result = self.vehicle.scan_trouble_codes()

        self.assertEqual(
            result.stored.status,
            "unavailable",
        )

        self.vehicle.poller.stop.assert_not_called()


class TestSupervisorScanQueue(unittest.TestCase):

    def setUp(self):

        self.vehicle = MagicMock()

        self.supervisor = ConnectionSupervisor(
            self.vehicle
        )

    def test_stopped_supervisor_rejects_scan(self):

        future = self.supervisor.request_trouble_codes()

        self.assertTrue(future.done())

        self.assertEqual(
            future.result().stored.status,
            "unavailable",
        )

        self.vehicle.scan_trouble_codes.assert_not_called()

    def test_duplicate_requests_coalesced(self):

        self.supervisor._set_state(
            ConnectionState.CONNECTED
        )

        with patch.object(
            self.supervisor,
            "is_running",
            return_value=True,
        ):

            first = self.supervisor.request_trouble_codes()
            second = self.supervisor.request_trouble_codes()

            self.assertIs(first, second)
            self.assertFalse(first.done())

        self.vehicle.scan_trouble_codes.assert_not_called()

    def test_scan_runs_on_supervisor_thread(self):

        self.vehicle.connect_adapter.return_value = True
        self.vehicle.is_connected.return_value = True
        self.vehicle.is_adapter_connected.return_value = True
        self.vehicle.poller.is_running.return_value = True

        self.vehicle.health.state.return_value = (
            ConnectionState.CONNECTED
        )

        threads = []

        def scan():

            threads.append(
                threading.current_thread().name
            )

            return simulated_report("mixed")

        self.vehicle.scan_trouble_codes.side_effect = scan

        self.supervisor.connect()

        try:

            deadline = time.monotonic() + 3.0

            while (
                self.supervisor.state()
                != ConnectionState.CONNECTED
                and time.monotonic() < deadline
            ):
                time.sleep(0.01)

            self.assertEqual(
                self.supervisor.state(),
                ConnectionState.CONNECTED,
            )

            future = (
                self.supervisor.request_trouble_codes()
            )

            report = future.result(timeout=3.0)

            self.assertEqual(
                report.stored.codes[0].code,
                "P0171",
            )

            self.assertEqual(
                threads,
                ["JeepOS-ConnectionSupervisor"],
            )

        finally:
            self.supervisor.disconnect()

    def test_shutdown_resolves_waiting_request(self):

        self.supervisor._dtc_future = Future()

        self.supervisor._finish_pending_dtc_request()

        result = (
            self.supervisor._dtc_future.result()
        )

        self.assertEqual(
            result.stored.status,
            "unavailable",
        )


class TestDashboardDTCController(unittest.TestCase):

    def setUp(self):

        self.vehicle = MagicMock()

        self.controller = TroubleCodeController(
            self.vehicle,
            "obd",
        )

    def test_open_page_does_not_scan(self):

        self.controller.toggle()

        self.assertTrue(self.controller.active)

        self.vehicle.request_trouble_codes.assert_not_called()

    def test_explicit_request_scans(self):

        future = Future()

        self.vehicle.request_trouble_codes.return_value = (
            future
        )

        self.controller.toggle()

        self.assertTrue(
            self.controller.request_scan()
        )

        self.assertTrue(self.controller.scanning)

        self.assertEqual(
            self.controller.report.stored.status,
            "scanning",
        )

        future.set_result(
            simulated_report("mixed")
        )

        self.controller.update()

        self.assertFalse(self.controller.scanning)

        self.assertEqual(
            self.controller.report.stored.codes[0].code,
            "P0171",
        )

    def test_duplicate_scan_blocked(self):

        self.vehicle.request_trouble_codes.return_value = (
            Future()
        )

        self.controller.toggle()

        self.assertTrue(self.controller.request_scan())
        self.assertFalse(self.controller.request_scan())

        self.vehicle.request_trouble_codes.assert_called_once()

    def test_hidden_page_cannot_scan(self):

        self.assertFalse(
            self.controller.request_scan()
        )

        self.vehicle.request_trouble_codes.assert_not_called()

    def test_simulator_does_not_access_vehicle(self):

        controller = TroubleCodeController(
            self.vehicle,
            "simulator",
            scenario="mixed",
        )

        controller.toggle()
        controller.request_scan()

        self.assertEqual(
            controller.report.pending.codes[0].code,
            "P0301",
        )

        self.vehicle.request_trouble_codes.assert_not_called()

    def test_error_is_not_empty_report(self):

        future = Future()

        self.vehicle.request_trouble_codes.return_value = (
            future
        )

        self.controller.toggle()
        self.controller.request_scan()

        future.set_exception(
            RuntimeError("Simulated scan failure")
        )

        self.controller.update()

        self.assertEqual(
            self.controller.report.stored.status,
            "error",
        )

        self.assertIsNone(
            self.controller.report.stored.codes
        )


if __name__ == "__main__":
    unittest.main()
