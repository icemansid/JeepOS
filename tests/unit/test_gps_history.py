"""Synthetic NAV-PVT through the actual history queue and HA receiver."""
import struct
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from custom_components.jeepos.archive import query_archive
from custom_components.jeepos.receiver import HistoryReceiver
from src.gps.history import gps_readings
from src.history.delivery import DeliveryQueue
from src.history.recorder import HistoricalRecorder
from src.obd.telemetry import VehicleTelemetry


class TestTripHistory(unittest.TestCase):
    def setUp(self):
        self.frame = bytearray(84)
        struct.pack_into("<IH6B", self.frame, 0, 0, 2026, 12, 13, 1, 2, 3, 7)
        self.frame[20:24] = bytes([3, 1, 0, 10])
        struct.pack_into("<4iI", self.frame, 24, -970000000, 440000000, 0, 304800, 1524)
        struct.pack_into("<iiII", self.frame, 60, 11176, 9000000, 5, 5000)
        self.reader = SimpleNamespace(latest=(1., self.frame), is_alive=lambda: True)

    def test_unusable(self):
        for ns in [999999999, 1500000000]:
            self.assertEqual(gps_readings(self.reader, ns), {})
        self.frame[21] = 0
        self.assertEqual(gps_readings(self.reader, 10**9), {})
        self.reader.latest = (1., b"bad")
        self.assertEqual(gps_readings(self.reader, 10**9), {})
        self.reader.latest = None
        self.assertEqual(gps_readings(self.reader, 10**9), {})

    def test_partial(self):
        self.frame[20] = 2
        self.frame[60:64] = bytes(4)
        values = gps_readings(self.reader, 10**9)
        self.assertNotIn("gps_altitude_ft", values)
        self.assertNotIn("gps_course_deg", values)
        self.assertEqual(values["gps_speed_mph"]["value"], 0)

    def test_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "obd.sqlite3"
            dest = Path(tmp) / "ha.sqlite3"
            start = datetime(2026, 12, 13, 1, 2, 3, tzinfo=timezone.utc)
            rec = HistoricalRecorder(path, source="obd", boot_id=str(uuid4()))
            rec.start()
            try:
                for i in range(3):
                    if i == 1:
                        rec.gps_reader = self.reader
                    stamp = start + timedelta(seconds=i)
                    self.assertTrue(rec.offer(VehicleTelemetry(timestamp=stamp),
                                              "connected", observed_at=stamp,
                                              monotonic_ns=i * 10**9))
            finally:
                rec.stop()
            batch = DeliveryQueue(path).next_batch()
            receiver = HistoryReceiver(dest)
            for _ in range(2):
                receiver.receive(device="wrangler", source="obd", payload=batch.payload)
            result = query_archive(dest, device="wrangler", source="obd",
                                   start=start, end=start + timedelta(minutes=1))
            old, fix, stale = [p["measurements"] for p in result["points"]]
            self.assertIsNone(old["gps_latitude"]["value"])
            self.assertIsNone(stale["gps_latitude"]["value"])
            for name, expected in dict(latitude=44, longitude=-97, speed_mph=25,
                                       altitude_ft=1000, course_deg=90, hacc_ft=5,
                                       satellites=10).items():
                self.assertAlmostEqual(fix["gps_" + name]["value"], expected)
