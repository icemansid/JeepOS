import obd

import argparse

from src.obd.adapter import (
    AdapterDiscoveryError,
    resolve_port,
)

BAUDRATE = 115200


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

    print("=== JeepOS Vehicle Discovery ===")
    print(f"Adapter: {port}")
    print(f"Baud rate: {BAUDRATE}")
    print("\nConnecting to vehicle...")

    connection = obd.OBD(
        portstr=port,
        baudrate=BAUDRATE,
        fast=False,
        timeout=5,
    )

    try:
        print(f"\nConnection status: {connection.status()}")

        if not connection.is_connected():
            print("Unable to establish ECU communication.")
            return 1

        print(f"Protocol: {connection.protocol_name()}")
        print(f"Protocol ID: {connection.protocol_id()}")

        print("\n=== Supported Commands ===")

        commands = sorted(
            connection.supported_commands,
            key=lambda command: command.name,
        )

        for command in commands:
            print(f"{command.name:25} {command.desc}")

        print(f"\nTotal supported commands: {len(commands)}")

        print("\n=== Vehicle Telemetry ===")

        commands = [
            obd.commands.RPM,
            obd.commands.SPEED,
            obd.commands.COOLANT_TEMP,
            obd.commands.INTAKE_TEMP,
            obd.commands.THROTTLE_POS,
            obd.commands.ENGINE_LOAD,
            obd.commands.ELM_VOLTAGE,
            obd.commands.CONTROL_MODULE_VOLTAGE,
            obd.commands.FUEL_LEVEL,
            obd.commands.INTAKE_PRESSURE,
            obd.commands.TIMING_ADVANCE,
            obd.commands.RUN_TIME,
        ]

        for command in commands:
            if not connection.supports(command):
                print(f"{command.name:25} NOT SUPPORTED")
                continue

            response = connection.query(command)

            if response.is_null():
                print(f"{command.name:25} NO DATA")
            else:
                print(f"{command.name:25} {response.value}")

    finally:
        connection.close()
        print("\nDisconnected from vehicle.")


if __name__ == "__main__":
    raise SystemExit(main())
