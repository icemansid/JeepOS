"""Exclusive read-only narrowband oxygen sensor sampling."""

from time import monotonic, sleep

import obd

from src.obd.connectivity import verify_ecu
from src.obd.oxygen_trace import (
    CHANNELS,
    DEFAULT_DURATION,
    REQUEST_INTERVAL,
    OxygenCapture,
    OxygenSample,
    decode_voltage,
    timestamp,
    validate_duration,
)


def extract_voltage(response, channel, expected_ecu=None):

    if response is None:

        return None, None

    frames = set()

    for message in response.messages:

        for frame in message.frames:

            data = getattr(frame, "data", None)

            if not data:

                continue

            if not isinstance(data, (bytes, bytearray)):

                raise ValueError("Invalid frame data")

            transmitter = getattr(
                frame,
                "tx_id",
                None,
            )

            if transmitter is None:

                raise ValueError(
                    "Missing transmitter identity"
                )

            frames.add(
                (transmitter, bytes(data))
            )

    if not frames:

        return None, None

    if len(frames) != 1:

        raise ValueError(
            "Conflicting oxygen sensor responses"
        )

    transmitter, payload = frames.pop()

    if (
        expected_ecu is not None
        and expected_ecu != transmitter
    ):

        raise ValueError(
            "Oxygen sensor ECU identity changed"
        )

    return (
        transmitter,
        decode_voltage(channel, payload),
    )


def capture_oxygen(
    connection,
    duration=DEFAULT_DURATION,
    stop_requested=None,
    *,
    clock=monotonic,
    wait=sleep,
):

    duration = validate_duration(duration)

    cancelled = (
        stop_requested
        if stop_requested is not None
        else lambda: False
    )

    created = timestamp()

    samples = []
    unsupported = []

    started = clock()

    def report(status, detail=""):

        return OxygenCapture(
            created,
            "obd",
            status,
            round(max(0.0, clock() - started), 4),
            tuple(samples),
            tuple(unsupported),
            detail,
        )

    if cancelled():

        return report(
            "cancelled",
            "Capture cancelled",
        )

    try:

        if connection is None:

            return report(
                "unavailable",
                "No adapter connection",
            )

        if str(connection.protocol_id()) != "2":

            return report(
                "unsupported",
                "SAE J1850 VPW required",
            )

        if verify_ecu(connection) is None:

            return report(
                "unavailable",
                "ECU communication not verified",
            )

        commands = {}

        for name, pid in CHANNELS.items():

            command = obd.commands[name]

            expected = (
                f"01{pid:02X}".encode("ascii")
            )

            if command.command != expected:

                raise RuntimeError(
                    "Unexpected oxygen sensor command"
                )

            if connection.supports(command):

                commands[name] = command

            else:

                unsupported.append(name)

        if not commands:

            return report(
                "unsupported",
                "No supported oxygen sensors",
            )

        started = clock()
        created = timestamp()

        channels = tuple(commands)

        index = 0
        transmitter = None

        while clock() - started < duration:

            if cancelled():

                return report(
                    "cancelled",
                    "Capture cancelled",
                )

            request_started = clock()

            name = channels[
                index % len(channels)
            ]

            index += 1

            try:

                response = connection.query(
                    commands[name]
                )

                ecu, voltage = extract_voltage(
                    response,
                    name,
                    transmitter,
                )

                if voltage is None:

                    status = "unavailable"

                else:

                    status = "available"

                    if transmitter is None:

                        transmitter = ecu

            except ValueError:

                voltage = None
                status = "error"

            except Exception:

                return report(
                    "error",
                    "Oxygen sensor communication interrupted",
                )

            samples.append(
                OxygenSample(
                    round(clock() - started, 4),
                    name,
                    status,
                    voltage,
                )
            )

            if cancelled():

                return report(
                    "cancelled",
                    "Capture cancelled",
                )

            delay = min(
                REQUEST_INTERVAL
                - (clock() - request_started),
                duration - (clock() - started),
            )

            if delay > 0:

                wait(delay)

        if cancelled():

            return report(
                "cancelled",
                "Capture cancelled",
            )

        if not any(
            sample.status == "available"
            for sample in samples
        ):

            return report(
                "unavailable",
                "No valid oxygen sensor samples",
            )

        return report("complete")

    except Exception:

        return report(
            "error",
            "Unable to initialize oxygen capture",
        )
