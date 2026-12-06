"""Exclusive, read-only SAE J1850 freeze-frame retrieval."""

from dataclasses import replace

import obd

from src.obd.connectivity import verify_ecu
from src.obd.freeze_frame import (
    FRAME_NUMBER,
    SENSORS,
    FreezeFrameReport,
    build_report,
    decode_capabilities,
    decode_trigger,
    request_bytes,
    response_data,
    timestamp,
)


def status_report(status, detail):

    return FreezeFrameReport(
        timestamp(),
        "obd",
        status,
        FRAME_NUMBER,
        detail=detail,
    )


def make_command(pid):
    """Construct an explicitly permitted Mode 02 request."""

    encoded = request_bytes(pid).hex().upper().encode(
        "ascii"
    )

    return obd.OBDCommand(
        f"FREEZE_FRAME_{pid:02X}",
        f"Freeze frame PID {pid:02X}",
        encoded,
        0,
        lambda messages: True,
        fast=False,
    )


def extract_payload(response, pid, expected_ecu=None):
    """Extract an unambiguous, unmodified legacy response."""

    if response is None:

        return None, None

    frames = []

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
                    "Missing ECU transmitter identity"
                )

            frames.append(
                (transmitter, bytes(data))
            )

    if not frames:

        return None, None

    unique = set(frames)

    if len(unique) != 1:

        raise ValueError(
            "Conflicting freeze-frame responses"
        )

    transmitter, payload = unique.pop()

    if (
        expected_ecu is not None
        and transmitter != expected_ecu
    ):

        raise ValueError(
            "Freeze-frame ECU identity changed"
        )

    length = (
        4 if pid == 0x00
        else 2 if pid == 0x02
        else SENSORS[pid].length
    )

    response_data(payload, pid, length)

    return transmitter, payload


def query_payload(connection, pid, expected_ecu=None):
    """Query only the explicit freeze-frame allowlist."""

    command = make_command(pid)

    # The library does not discover these explicit
    # three-byte Mode 02 commands automatically.
    # Only the locally constructed allowlist is forced.
    response = connection.query(
        command,
        force=True,
    )

    return extract_payload(
        response,
        pid,
        expected_ecu,
    )


def read_freeze_frame(connection, stop_requested=None):
    """Read frame zero while exclusively owning the adapter."""

    cancelled = (
        stop_requested
        if stop_requested is not None
        else lambda: False
    )

    def cancellation_report():

        return status_report(
            "unavailable",
            "Freeze-frame request cancelled",
        )

    if cancelled():

        return cancellation_report()

    try:

        if connection is None:

            return status_report(
                "unavailable",
                "No adapter connection",
            )

        if str(connection.protocol_id()) != "2":

            return status_report(
                "unsupported",
                "SAE J1850 VPW protocol required",
            )

        if verify_ecu(connection) is None:

            return status_report(
                "unavailable",
                "ECU communication not verified",
            )

        if cancelled():

            return cancellation_report()

        transmitter, trigger_payload = query_payload(
            connection,
            0x02,
        )

        if trigger_payload is None:

            return build_report(None, {})

        trigger = decode_trigger(trigger_payload)

        if trigger is None:

            return build_report(
                trigger_payload,
                {},
            )

        if cancelled():

            return cancellation_report()

        _, capability_payload = query_payload(
            connection,
            0x00,
            transmitter,
        )

        if capability_payload is None:

            report = build_report(
                trigger_payload,
                {},
            )

            return replace(
                report,
                detail=(
                    "Freeze-frame capability bitmap "
                    "not received; measurements not queried"
                ),
            )

        supported = decode_capabilities(
            capability_payload
        )

        payloads = {}

        for pid in SENSORS:

            if cancelled():

                return cancellation_report()

            if pid not in supported:
                continue

            try:

                _, payload = query_payload(
                    connection,
                    pid,
                    transmitter,
                )

                payloads[pid] = payload

            except ValueError:

                # Preserve malformed data classification
                # without publishing the raw response.
                payloads[pid] = b""

            except Exception:

                return status_report(
                    "error",
                    "Freeze-frame communication interrupted",
                )

        if cancelled():

            return cancellation_report()

        _, final_trigger = query_payload(
            connection,
            0x02,
            transmitter,
        )

        if cancelled():

            return cancellation_report()

        if final_trigger != trigger_payload:

            return status_report(
                "error",
                "Freeze-frame trigger changed during retrieval",
            )

        return build_report(
            trigger_payload,
            payloads,
            supported=supported,
        )

    except ValueError:

        return status_report(
            "error",
            "Invalid or conflicting freeze-frame response",
        )

    except Exception:

        return status_report(
            "error",
            "Freeze-frame retrieval failed",
        )
