"""Read-only SAE J1850 diagnostic trouble code reporting."""

from dataclasses import dataclass
from datetime import datetime, timezone

import obd

from obd.decoders import DTC
from src.obd.connectivity import verify_ecu


@dataclass(frozen=True)
class TroubleCode:
    code: str
    description: str


@dataclass(frozen=True)
class TroubleCodeGroup:
    status: str
    codes: tuple[TroubleCode, ...] | None = None
    detail: str = ""


@dataclass(frozen=True)
class TroubleCodeReport:
    timestamp: str
    stored: TroubleCodeGroup
    pending: TroubleCodeGroup
    source: str


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def status_report(status, detail="", source="obd"):
    """Represent a diagnostic state without inventing codes."""

    group = TroubleCodeGroup(
        status=status,
        detail=detail,
    )

    return TroubleCodeReport(
        timestamp(),
        group,
        group,
        source,
    )


def decode_j1850_codes(messages, response_mode):
    """Decode DTC pairs from original J1850 response frames."""

    if response_mode not in (0x43, 0x47):
        raise ValueError("Unexpected DTC response mode")

    if not messages:
        raise ValueError("No response messages")

    codes = {}

    for message in messages:
        frames = message.frames

        if not frames:
            raise ValueError("Missing response frames")

        # python-obd's generic legacy multiline parser
        # may modify Mode 07 data. Do not accept it
        # until that case has been independently validated.
        if response_mode == 0x47 and len(frames) > 1:
            raise ValueError(
                "Multiframe pending DTC response not validated"
            )

        for frame in frames:
            payload = bytes(frame.data)

            if len(payload) < 3 or len(payload) % 2 == 0:
                raise ValueError("Malformed DTC response length")

            if payload[0] != response_mode:
                raise ValueError("Unexpected response mode")

            for offset in range(1, len(payload), 2):
                value = int.from_bytes(
                    payload[offset:offset + 2],
                    "big",
                )

                if value == 0:
                    continue

                category = "PCBU"[(value >> 14) & 3]
                code = f"{category}{value & 0x3FFF:04X}"

                codes[code] = TroubleCode(
                    code=code,
                    description=DTC.get(code, ""),
                )

    return tuple(codes.values())


def query_group(connection, command, response_mode):

    try:
        if connection.status() != obd.OBDStatus.CAR_CONNECTED:
            return TroubleCodeGroup(
                "unavailable",
                detail="ECU communication unavailable",
            )

        if not connection.supports(command):
            return TroubleCodeGroup("unsupported")

        response = connection.query(command)

        if connection.status() != obd.OBDStatus.CAR_CONNECTED:
            return TroubleCodeGroup(
                "unavailable",
                detail="ECU communication lost",
            )

        if response is None or not response.messages:
            return TroubleCodeGroup(
                "unavailable",
                detail="No diagnostic response",
            )

        if response.command != command:
            raise ValueError("Unexpected response command")

        # python-OBD preserves adapter text as a frame with no payload.
        # Only a positive ECU reply can establish an empty code list.
        if all(
            len(message.frames) == 1
            and not message.frames[0].data
            and getattr(message.frames[0], "raw", "").strip().upper() == "NO DATA"
            for message in response.messages
        ):
            return TroubleCodeGroup(
                "unavailable",
                detail="Adapter returned NO DATA. Code list unknown.",
            )

        codes = decode_j1850_codes(
            response.messages,
            response_mode,
        )

        return TroubleCodeGroup("ok", codes)

    except Exception as error:
        return TroubleCodeGroup(
            "error",
            detail=str(error),
        )


def read_trouble_codes(connection):
    """Read DTCs using an existing, exclusively owned connection.

    Never opens a serial connection or clears diagnostic codes.
    Must not run concurrently with telemetry polling.
    """

    unavailable = TroubleCodeGroup(
        "unavailable",
        detail="ECU communication not verified",
    )

    if verify_ecu(connection) is None:
        return TroubleCodeReport(
            timestamp(),
            unavailable,
            unavailable,
            "obd",
        )

    try:
        supported_protocol = str(connection.protocol_id()) == "2"
    except Exception:
        supported_protocol = False

    if not supported_protocol:
        unsupported = TroubleCodeGroup(
            "unsupported",
            detail="Only SAE J1850 VPW is currently validated",
        )

        return TroubleCodeReport(
            timestamp(),
            unsupported,
            unsupported,
            "obd",
        )

    stored = query_group(
        connection,
        obd.commands.GET_DTC,
        0x43,
    )

    pending = query_group(
        connection,
        obd.commands.GET_CURRENT_DTC,
        0x47,
    )

    return TroubleCodeReport(
        timestamp(),
        stored,
        pending,
        "obd",
    )


SCENARIOS = (
    "clear",
    "stored",
    "pending",
    "mixed",
    "unavailable",
)


def simulated_report(scenario="clear"):

    if scenario not in SCENARIOS:
        raise ValueError("Unknown diagnostic scenario")

    empty = TroubleCodeGroup("ok", ())

    stored = empty
    pending = empty

    if scenario in ("stored", "mixed"):
        stored = TroubleCodeGroup(
            "ok",
            (
                TroubleCode(
                    "P0171",
                    "System too lean, Bank 1",
                ),
            ),
        )

    if scenario in ("pending", "mixed"):
        pending = TroubleCodeGroup(
            "ok",
            (
                TroubleCode(
                    "P0301",
                    "Cylinder 1 misfire detected",
                ),
            ),
        )

    if scenario == "unavailable":
        stored = pending = TroubleCodeGroup(
            "unavailable",
            detail="Simulated communication interruption",
        )

    return TroubleCodeReport(
        timestamp(),
        stored,
        pending,
        "simulator",
    )


def format_report(report):

    lines = [
        "=== JeepOS Diagnostic Trouble Codes ===",
        f"Source: {report.source}",
        f"Timestamp: {report.timestamp}",
        "",
    ]

    for label, group in (
        ("Stored codes", report.stored),
        ("Pending codes", report.pending),
    ):
        lines.append(f"--- {label} ---")

        if group.status != "ok":
            lines.append(group.status.upper())

            if group.detail:
                lines.append(group.detail)

        elif not group.codes:
            lines.append("No codes returned")

        else:
            for code in group.codes:
                description = (
                    code.description
                    or "Description unavailable"
                )

                lines.append(
                    f"{code.code}: {description}"
                )

        lines.append("")

    lines.append("Read-only diagnostic report.")

    return "\n".join(lines)
