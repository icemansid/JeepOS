"""Historical narrowband oxygen sensor capture reports."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from math import isfinite, sin
from statistics import mean
from types import MappingProxyType

import json


CHANNELS = MappingProxyType({
    "O2_B1S1": 0x14,
    "O2_B1S2": 0x15,
    "O2_B2S1": 0x18,
    "O2_B2S2": 0x19,
})

DEFAULT_DURATION = 15.0
MAX_DURATION = 30.0
REQUEST_INTERVAL = 0.125


@dataclass(frozen=True)
class OxygenSample:

    elapsed: float
    channel: str
    status: str
    voltage: float | None = None


@dataclass(frozen=True)
class OxygenCapture:

    timestamp: str
    source: str
    status: str
    duration: float
    samples: tuple[OxygenSample, ...] = ()
    unsupported: tuple[str, ...] = ()
    detail: str = ""


def timestamp():

    return datetime.now(timezone.utc).isoformat()


def validate_duration(duration):

    if (
        not isinstance(duration, (int, float))
        or not isfinite(duration)
        or not 1.0 <= duration <= MAX_DURATION
    ):

        raise ValueError(
            "Capture duration must be between 1 and 30 seconds"
        )

    return float(duration)


def decode_voltage(channel, payload):

    if channel not in CHANNELS:

        raise ValueError("Unknown oxygen sensor")

    if not isinstance(payload, (bytes, bytearray)):

        raise ValueError("Invalid response type")

    if len(payload) != 4:

        raise ValueError("Invalid oxygen sensor response length")

    expected = bytes(
        (0x41, CHANNELS[channel])
    )

    if payload[:2] != expected:

        raise ValueError("Unexpected oxygen sensor response")

    # Byte A is narrowband sensor voltage.
    # Byte B is an associated trim field, not voltage.
    return round(payload[2] * 0.005, 3)


def channel_statistics(report, channel):

    if channel not in CHANNELS:

        raise ValueError("Unknown oxygen sensor")

    samples = [
        sample
        for sample in report.samples
        if sample.channel == channel
    ]

    values = [
        sample.voltage
        for sample in samples
        if (
            sample.status == "available"
            and sample.voltage is not None
            and isfinite(sample.voltage)
        )
    ]

    return {
        "requests": len(samples),
        "available": len(values),
        "failed": len(samples) - len(values),
        "minimum": min(values) if values else None,
        "maximum": max(values) if values else None,
        "average": mean(values) if values else None,
    }


def simulated_capture(
    scenario="normal",
    duration=DEFAULT_DURATION,
):

    duration = validate_duration(duration)

    if scenario not in (
        "normal",
        "partial",
        "unavailable",
        "unsupported",
        "engine-off",
    ):

        raise ValueError("Unknown oxygen simulation scenario")

    if scenario == "unavailable":

        return OxygenCapture(
            timestamp(),
            "simulator",
            "unavailable",
            0.0,
            detail="Simulated communication unavailable",
        )

    unsupported = (
        ("O2_B2S2",)
        if scenario == "unsupported"
        else ()
    )

    channels = [
        name for name in CHANNELS
        if name not in unsupported
    ]

    samples = []

    count = int(duration / REQUEST_INTERVAL)

    for index in range(count):

        elapsed = index * REQUEST_INTERVAL

        channel = channels[
            index % len(channels)
        ]

        if (
            scenario == "partial"
            and index % 11 == 0
        ):

            samples.append(
                OxygenSample(
                    elapsed,
                    channel,
                    "unavailable",
                )
            )

            continue

        if scenario == "engine-off":

            voltage = 1.0

        elif channel == "O2_B1S1":

            voltage = (
                0.48
                + 0.34 * sin(elapsed * 4.2)
            )

        elif channel == "O2_B2S1":

            voltage = (
                0.49
                + 0.34 * sin(elapsed * 4.0 + 0.7)
            )

        elif channel == "O2_B1S2":

            voltage = (
                0.85
                + 0.015 * sin(elapsed * 2.1)
            )

        else:

            voltage = (
                0.96
                + 0.025 * sin(elapsed * 2.4)
            )

        samples.append(
            OxygenSample(
                round(elapsed, 4),
                channel,
                "available",
                round(voltage, 3),
            )
        )

    return OxygenCapture(
        timestamp(),
        "simulator",
        "complete",
        duration,
        tuple(samples),
        unsupported,
        detail="Synthetic diagnostic example",
    )


def capture_json(report):

    return json.dumps(
        asdict(report),
        indent=2,
        allow_nan=False,
    )
