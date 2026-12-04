"""Hardware-independent OBD-II adapter discovery tests."""

import os
import unittest

from types import SimpleNamespace
from unittest.mock import patch

from src.obd.adapter import (
    AdapterNotFoundError,
    AmbiguousAdapterError,
    discover_adapters,
    is_supported_adapter,
    resolve_port,
)


def make_port(
    device="/dev/ttyUSB0",
    vid=0x0403,
    pid=0x6015,
    manufacturer="Vgate",
    product="vLinker FS",
    description="vLinker FS",
):
    return SimpleNamespace(
        device=device,
        vid=vid,
        pid=pid,
        manufacturer=manufacturer,
        product=product,
        description=description,
    )


class TestAdapterIdentification(unittest.TestCase):

    def test_supported_adapter(self):
        self.assertTrue(
            is_supported_adapter(make_port())
        )

    def test_unsupported_vendor(self):
        self.assertFalse(
            is_supported_adapter(make_port(vid=0x1234))
        )

    def test_unsupported_product_id(self):
        self.assertFalse(
            is_supported_adapter(make_port(pid=0x1234))
        )

    def test_generic_ftdi_adapter_rejected(self):
        port = make_port(
            manufacturer="FTDI",
            product="USB Serial",
            description="USB Serial Converter",
        )

        self.assertFalse(is_supported_adapter(port))

    def test_case_insensitive_identification(self):
        port = make_port(
            product="VLINKER FS",
            description="VLINKER FS",
        )

        self.assertTrue(is_supported_adapter(port))

    def test_missing_usb_identification(self):
        port = make_port(vid=None, pid=None)

        self.assertFalse(is_supported_adapter(port))

    def test_missing_product_information(self):
        port = make_port(
            manufacturer=None,
            product=None,
            description=None,
        )

        self.assertFalse(is_supported_adapter(port))

    def test_product_description_identification(self):
        port = make_port(
            product=None,
            description="Vgate vLinker FS",
        )

        self.assertTrue(is_supported_adapter(port))


class TestAdapterDiscovery(unittest.TestCase):

    def setUp(self):
        environment = patch.dict(os.environ, {}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

        enumeration = patch(
            "src.obd.adapter.list_ports.comports"
        )

        self.ports = enumeration.start()
        self.ports.return_value = []
        self.addCleanup(enumeration.stop)

    def test_no_adapters(self):
        self.assertEqual(discover_adapters(), [])

    def test_single_adapter(self):
        self.ports.return_value = [make_port()]

        self.assertEqual(
            discover_adapters(),
            ["/dev/ttyUSB0"],
        )

    def test_unrecognized_adapter_ignored(self):
        self.ports.return_value = [
            make_port(
                device="/dev/ttyUSB0",
                vid=0x1234,
            ),
            make_port(device="/dev/ttyUSB1"),
        ]

        self.assertEqual(
            discover_adapters(),
            ["/dev/ttyUSB1"],
        )

    def test_multiple_adapters_sorted(self):
        self.ports.return_value = [
            make_port(device="/dev/ttyUSB1"),
            make_port(device="/dev/ttyUSB0"),
        ]

        self.assertEqual(
            discover_adapters(),
            ["/dev/ttyUSB0", "/dev/ttyUSB1"],
        )

    def test_duplicate_device_removed(self):
        self.ports.return_value = [
            make_port(),
            make_port(),
        ]

        self.assertEqual(
            discover_adapters(),
            ["/dev/ttyUSB0"],
        )

    def test_explicit_port(self):
        self.assertEqual(
            resolve_port("/dev/custom"),
            "/dev/custom",
        )

        self.ports.assert_not_called()

    def test_explicit_port_overrides_environment(self):
        os.environ["JEEPOS_OBD_PORT"] = "/dev/environment"

        self.assertEqual(
            resolve_port("/dev/explicit"),
            "/dev/explicit",
        )

        self.ports.assert_not_called()

    def test_environment_port(self):
        os.environ["JEEPOS_OBD_PORT"] = "/dev/environment"

        self.assertEqual(
            resolve_port(),
            "/dev/environment",
        )

        self.ports.assert_not_called()

    def test_environment_overrides_discovery(self):
        os.environ["JEEPOS_OBD_PORT"] = "/dev/environment"
        self.ports.return_value = [make_port()]

        self.assertEqual(
            resolve_port(),
            "/dev/environment",
        )

        self.ports.assert_not_called()

    def test_empty_environment_uses_discovery(self):
        os.environ["JEEPOS_OBD_PORT"] = "   "
        self.ports.return_value = [make_port()]

        self.assertEqual(
            resolve_port(),
            "/dev/ttyUSB0",
        )

    def test_explicit_port_whitespace_removed(self):
        self.assertEqual(
            resolve_port("  /dev/ttyUSB0  "),
            "/dev/ttyUSB0",
        )

    def test_environment_whitespace_removed(self):
        os.environ["JEEPOS_OBD_PORT"] = "  /dev/ttyUSB0  "

        self.assertEqual(
            resolve_port(),
            "/dev/ttyUSB0",
        )

    def test_empty_explicit_port_rejected(self):
        with self.assertRaises(ValueError):
            resolve_port("")

    def test_whitespace_explicit_port_rejected(self):
        with self.assertRaises(ValueError):
            resolve_port("   ")

    def test_automatic_resolution(self):
        self.ports.return_value = [make_port()]

        self.assertEqual(
            resolve_port(),
            "/dev/ttyUSB0",
        )

    def test_missing_adapter_error(self):
        with self.assertRaises(AdapterNotFoundError):
            resolve_port()

    def test_ambiguous_adapter_error(self):
        self.ports.return_value = [
            make_port(device="/dev/ttyUSB0"),
            make_port(device="/dev/ttyUSB1"),
        ]

        with self.assertRaises(AmbiguousAdapterError):
            resolve_port()

    def test_adapter_detected_on_later_attempt(self):
        self.ports.return_value = []

        with self.assertRaises(AdapterNotFoundError):
            resolve_port()

        self.ports.return_value = [make_port()]

        self.assertEqual(
            resolve_port(),
            "/dev/ttyUSB0",
        )


if __name__ == "__main__":
    unittest.main()
