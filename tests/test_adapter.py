import serial
import time

import argparse

from src.obd.adapter import (
    AdapterDiscoveryError,
    resolve_port,
)

BAUDRATE = 115200


def send_command(adapter, command, timeout=5):
    adapter.reset_input_buffer()
    adapter.write((command + "\r").encode("ascii"))
    adapter.flush()

    deadline = time.monotonic() + timeout
    response = bytearray()

    while time.monotonic() < deadline:
        data = adapter.read(1)

        if data == b">":
            if response.strip():
                break
            continue

        if data:
            response.extend(data)

    return response.decode(
        "ascii", errors="replace"
    ).strip()


def main():
    parser = argparse.ArgumentParser(
        description="JeepOS OBD-II hardware diagnostics"
    )

    parser.add_argument(
        "--port",
        default=None,
        help="Serial port override (default: automatic discovery)",
    )

    args = parser.parse_args()

    try:
        port = resolve_port(args.port)
    except (AdapterDiscoveryError, ValueError) as error:
        parser.exit(1, f"{error}\n")

    print("=== JeepOS OBD-II Adapter Diagnostics ===")
    print(f"Port: {port}")
    print(f"Baud rate: {BAUDRATE}")

    commands = [
        ("ATZ", "Reset adapter"),
        ("ATE0", "Disable command echo"),
        ("ATL0", "Disable line feeds"),
        ("ATS0", "Disable spaces"),
        ("ATH0", "Disable headers"),
        ("ATI", "Firmware identification"),
        ("AT@1", "Device description"),
        ("STI", "Extended firmware identification"),
        ("ATRV", "Vehicle battery voltage"),
        ("ATSP0", "Automatic protocol selection"),
        ("ATDP", "Current protocol description"),
        ("ATDPN", "Current protocol number"),
    ]

    try:
        with serial.Serial(
            port=port,
            baudrate=BAUDRATE,
            timeout=0.1,
            write_timeout=3,
        ) as adapter:

            time.sleep(1)

            for command, description in commands:
                response = send_command(adapter, command)

                print(f"\n{command} - {description}")
                print(f"Response: {response or 'NO RESPONSE'}")

    except serial.SerialException as error:
        print(f"Serial error: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
