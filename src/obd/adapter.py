"""Portable OBD-II serial adapter discovery."""

import os

from serial.tools import list_ports


PORT_ENVIRONMENT_VARIABLE = "JEEPOS_OBD_PORT"

SUPPORTED_USB_IDS = {
    (0x0403, 0x6015),
}


class AdapterDiscoveryError(RuntimeError):
    """Unable to select an OBD-II adapter."""


class AdapterNotFoundError(AdapterDiscoveryError):
    """No recognized OBD-II adapter is available."""


class AmbiguousAdapterError(AdapterDiscoveryError):
    """Multiple recognized OBD-II adapters are available."""


def is_supported_adapter(port) -> bool:
    """Identify a recognized USB OBD-II adapter."""

    usb_id = (port.vid, port.pid)

    if usb_id not in SUPPORTED_USB_IDS:
        return False

    description = " ".join(
        str(value or "")
        for value in (
            port.manufacturer,
            port.product,
            port.description,
        )
    ).lower()

    return "vlinker" in description and "fs" in description


def discover_adapters() -> list[str]:
    """Return recognized serial adapter device paths."""

    return sorted({
        port.device
        for port in list_ports.comports()
        if is_supported_adapter(port)
    })


def resolve_port(port: str | None = None) -> str:
    """Resolve the configured or automatically discovered port."""

    if port is not None:
        if not port.strip():
            raise ValueError("Explicit OBD-II port cannot be empty")

        return port.strip()

    configured = os.environ.get(
        PORT_ENVIRONMENT_VARIABLE, ""
    ).strip()

    if configured:
        return configured

    candidates = discover_adapters()

    if not candidates:
        raise AdapterNotFoundError(
            "No recognized OBD-II adapter found. "
            "Connect a supported adapter or configure "
            "--port or JEEPOS_OBD_PORT."
        )

    if len(candidates) > 1:
        raise AmbiguousAdapterError(
            "Multiple OBD-II adapters found: "
            + ", ".join(candidates)
            + ". Configure an explicit serial port."
        )

    return candidates[0]
