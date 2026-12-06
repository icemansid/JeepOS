"""Read-only freeze-frame decoding and offline simulation."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from types import MappingProxyType

import json


FRAME_NUMBER = 0


@dataclass(frozen=True)
class FreezeFrameSensor:
    name: str
    unit: str
    length: int
    decoder: object


@dataclass(frozen=True)
class FreezeFrameReading:
    name: str
    unit: str
    status: str
    value: float | None = None


@dataclass(frozen=True)
class FreezeFrameReport:
    timestamp: str
    source: str
    status: str
    frame_number: int
    trigger_code: str | None = None
    readings: tuple[FreezeFrameReading, ...] = ()
    detail: str = ""


def percentage(data):
    return data[0] * 100.0 / 255.0


def temperature_f(data):
    return (data[0] - 40) * 1.8 + 32


def fuel_trim(data):
    return (data[0] - 128) * 100.0 / 128


SENSORS = MappingProxyType({
    0x04: FreezeFrameSensor(
        "engine_load_pct", "%", 1, percentage
    ),
    0x05: FreezeFrameSensor(
        "coolant_temp_f", "F", 1, temperature_f
    ),
    0x06: FreezeFrameSensor(
        "short_fuel_trim_1_pct", "%", 1, fuel_trim
    ),
    0x07: FreezeFrameSensor(
        "long_fuel_trim_1_pct", "%", 1, fuel_trim
    ),
    0x08: FreezeFrameSensor(
        "short_fuel_trim_2_pct", "%", 1, fuel_trim
    ),
    0x09: FreezeFrameSensor(
        "long_fuel_trim_2_pct", "%", 1, fuel_trim
    ),
    0x0B: FreezeFrameSensor(
        "manifold_pressure_kpa",
        "kPa",
        1,
        lambda data: float(data[0]),
    ),
    0x0C: FreezeFrameSensor(
        "engine_rpm",
        "rpm",
        2,
        lambda data: int.from_bytes(data, "big") / 4,
    ),
    0x0D: FreezeFrameSensor(
        "vehicle_speed_mph",
        "mph",
        1,
        lambda data: data[0] * 0.621371192237334,
    ),
    0x0E: FreezeFrameSensor(
        "ignition_timing_deg",
        "deg",
        1,
        lambda data: data[0] / 2 - 64,
    ),
    0x0F: FreezeFrameSensor(
        "intake_temp_f", "F", 1, temperature_f
    ),
    0x11: FreezeFrameSensor(
        "throttle_position_pct", "%", 1, percentage
    ),
})


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def request_bytes(pid):
    """Construct an allowed frame-zero read request."""

    if pid not in (0x00, 0x02) and pid not in SENSORS:
        raise ValueError("Unsupported freeze-frame PID")

    return bytes((0x02, pid, FRAME_NUMBER))


def response_data(payload, pid, length):
    """Validate service, PID, frame number and data length."""

    if not isinstance(payload, (bytes, bytearray)):
        raise ValueError("Invalid response type")

    payload = bytes(payload)

    expected_header = bytes(
        (0x42, pid, FRAME_NUMBER)
    )

    if len(payload) != length + 3:
        raise ValueError("Incorrect response length")

    if payload[:3] != expected_header:
        raise ValueError("Invalid response header")

    return payload[3:]


def decode_trigger(payload):
    """Decode PID 02 without interpreting zero as a fault."""

    data = response_data(payload, 0x02, 2)

    if data == b"\x00\x00":
        return None

    first, second = data

    category = "PCBU"[first >> 6]

    return (
        f"{category}"
        f"{(first >> 4) & 0x03}"
        f"{first & 0x0F:X}"
        f"{second:02X}"
    )


def decode_capabilities(payload):
    """Return advertised PIDs from a valid Mode 02 bitmap."""

    data = response_data(payload, 0x00, 4)

    bitmap = int.from_bytes(data, "big")

    return frozenset(
        pid
        for pid in range(1, 33)
        if bitmap & (1 << (32 - pid))
    )


def decode_reading(pid, payload):

    config = SENSORS[pid]

    if payload is None:

        return FreezeFrameReading(
            config.name,
            config.unit,
            "unavailable",
        )

    try:

        data = response_data(
            payload,
            pid,
            config.length,
        )

        value = config.decoder(data)

    except (ValueError, TypeError, IndexError):

        return FreezeFrameReading(
            config.name,
            config.unit,
            "error",
        )

    return FreezeFrameReading(
        config.name,
        config.unit,
        "available",
        round(value, 4),
    )


def build_report(
    trigger_payload,
    payloads,
    *,
    source="obd",
    supported=None,
):
    """Build a report from validated frame-zero responses."""

    created = timestamp()

    if trigger_payload is None:

        return FreezeFrameReport(
            created,
            source,
            "unavailable",
            FRAME_NUMBER,
            detail="Freeze-frame trigger not received",
        )

    try:
        trigger = decode_trigger(trigger_payload)

    except (ValueError, TypeError):

        return FreezeFrameReport(
            created,
            source,
            "error",
            FRAME_NUMBER,
            detail="Invalid freeze-frame trigger response",
        )

    if trigger is None:

        return FreezeFrameReport(
            created,
            source,
            "empty",
            FRAME_NUMBER,
            detail="No freeze-frame data stored",
        )

    readings = []

    for pid, config in SENSORS.items():

        if supported is not None and pid not in supported:

            reading = FreezeFrameReading(
                config.name,
                config.unit,
                "unsupported",
            )

        else:

            reading = decode_reading(
                pid,
                payloads.get(pid),
            )

        readings.append(reading)

    return FreezeFrameReport(
        created,
        source,
        "stored",
        FRAME_NUMBER,
        trigger,
        tuple(readings),
    )


def simulated_report(scenario):

    if scenario not in (
        "stored",
        "empty",
        "partial",
        "unavailable",
        "malformed",
    ):
        raise ValueError("Unknown simulation scenario")

    payloads = {
        0x04: bytes.fromhex("42 04 00 6B"),
        0x05: bytes.fromhex("42 05 00 82"),
        0x06: bytes.fromhex("42 06 00 98"),
        0x07: bytes.fromhex("42 07 00 90"),
        0x08: bytes.fromhex("42 08 00 84"),
        0x09: bytes.fromhex("42 09 00 88"),
        0x0B: bytes.fromhex("42 0B 00 33"),
        0x0C: bytes.fromhex("42 0C 00 21 98"),
        0x0D: bytes.fromhex("42 0D 00 48"),
        0x0E: bytes.fromhex("42 0E 00 A4"),
        0x0F: bytes.fromhex("42 0F 00 46"),
        0x11: bytes.fromhex("42 11 00 47"),
    }

    trigger = bytes.fromhex("42 02 00 01 71")

    if scenario == "empty":
        trigger = bytes.fromhex("42 02 00 00 00")

    elif scenario == "unavailable":
        trigger = None

    elif scenario == "malformed":
        trigger = bytes.fromhex("42 02 01 01 71")

    elif scenario == "partial":
        del payloads[0x0C]
        del payloads[0x06]
        payloads[0x05] = bytes.fromhex("42 05 00")

    return build_report(
        trigger,
        payloads,
        source="simulator",
    )


def report_json(report):

    return json.dumps(
        asdict(report),
        indent=2,
        allow_nan=False,
    )
