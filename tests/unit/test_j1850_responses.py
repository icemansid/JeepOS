"""Offline regression tests for SAE J1850 VPW response handling."""

import unittest

import obd

from obd.protocols import SAE_J1850_VPW


# Synthetic initialization frame using the discovered PID bitmap.
# The trailing checksum byte is not validated by this library parser.
# These tests exercise decoding, not physical wire-level integrity.

INITIALIZATION_FRAME = (
    "48 6B 10 41 00 BF BE B9 90 00"
)

# Representative historical diagnostic response frames.
# No unique vehicle identifiers are included.

SAMPLES = {
    "0104": "48 6B 10 41 04 00 DC",
    "0105": "48 6B 10 41 05 30 DA",
    "010B": "48 6B 10 41 0B 5F 1A",
    "010C": "48 6B 10 41 0C 00 00 53",
    "010D": "48 6B 10 41 0D 00 CA",
    "010E": "48 6B 10 41 0E 80 38",
    "010F": "48 6B 10 41 0F 30 18",
    "0111": "48 6B 10 41 11 1E 62",
}


class TestJ1850Responses(unittest.TestCase):

    def setUp(self):
        self.protocol = SAE_J1850_VPW(
            [INITIALIZATION_FRAME]
        )

    def decode(self, command, lines):

        pid = int(command[2:], 16)

        messages = self.protocol(lines)

        return obd.commands[1][pid](messages)

    def test_normal_responses(self):

        for command, frame in SAMPLES.items():
            with self.subTest(command=command):

                response = self.decode(
                    command,
                    [frame],
                )

                self.assertFalse(response.is_null())

    def test_mixed_bus_error_responses(self):

        for command, frame in SAMPLES.items():
            with self.subTest(command=command):

                normal = self.decode(
                    command,
                    [frame],
                )

                mixed = self.decode(
                    command,
                    [frame, "BUS ERROR"],
                )

                self.assertFalse(normal.is_null())
                self.assertFalse(mixed.is_null())

                self.assertEqual(
                    mixed.value,
                    normal.value,
                )

    def test_reversed_mixed_responses(self):

        for command, frame in SAMPLES.items():
            with self.subTest(command=command):

                normal = self.decode(
                    command,
                    [frame],
                )

                mixed = self.decode(
                    command,
                    ["BUS ERROR", frame],
                )

                self.assertFalse(normal.is_null())
                self.assertFalse(mixed.is_null())

                self.assertEqual(
                    mixed.value,
                    normal.value,
                )

    def test_error_only_responses(self):

        for command in SAMPLES:
            with self.subTest(command=command):

                response = self.decode(
                    command,
                    ["BUS ERROR"],
                )

                self.assertTrue(response.is_null())

    def test_no_data_responses(self):

        for command in SAMPLES:
            with self.subTest(command=command):

                response = self.decode(
                    command,
                    ["NO DATA"],
                )

                self.assertTrue(response.is_null())


if __name__ == "__main__":
    unittest.main()
