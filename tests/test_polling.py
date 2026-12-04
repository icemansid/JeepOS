import time
import statistics
import obd

PORT = (
    "/dev/serial/by-id/"
    "usb-www.vgatemall.com_vLinker_FS_YOUR-SERIAL-if00-port0"
)

BAUDRATE = 115200
SAMPLES = 10


def main():
    print("=== JeepOS OBD-II Performance Benchmark ===")

    connection = obd.OBD(
        portstr=PORT,
        baudrate=BAUDRATE,
        protocol="2",
        fast=False,
        timeout=2,
    )

    try:
        if not connection.is_connected():
            print("Unable to connect to vehicle.")
            return

        print(f"Protocol: {connection.protocol_name()}")
        print(f"Samples per command: {SAMPLES}\n")

        commands = [
            obd.commands.RPM,
            obd.commands.SPEED,
            obd.commands.THROTTLE_POS,
            obd.commands.ENGINE_LOAD,
            obd.commands.COOLANT_TEMP,
            obd.commands.INTAKE_TEMP,
            obd.commands.INTAKE_PRESSURE,
            obd.commands.TIMING_ADVANCE,
            obd.commands.ELM_VOLTAGE,
        ]

        print(
            f"{'Command':22} "
            f"{'Avg ms':>8} "
            f"{'Min ms':>8} "
            f"{'Max ms':>8} "
            f"{'Success':>8} "
            f"{'Hz':>6}"
        )

        print("-" * 70)

        for command in commands:
            if not connection.supports(command):
                print(f"{command.name:22} UNSUPPORTED")
                continue

            timings = []
            successful = 0

            for _ in range(SAMPLES):
                start = time.monotonic()

                response = connection.query(command)

                elapsed = time.monotonic() - start
                timings.append(elapsed * 1000)

                if not response.is_null():
                    successful += 1

            average = statistics.mean(timings)
            frequency = successful / (sum(timings) / 1000)

            print(
                f"{command.name:22} "
                f"{average:8.1f} "
                f"{min(timings):8.1f} "
                f"{max(timings):8.1f} "
                f"{successful:3}/{SAMPLES:<4} "
                f"{frequency:6.2f}"
            )

    except KeyboardInterrupt:
        print("\nBenchmark stopped.")

    finally:
        connection.close()
        print("\nDisconnected from vehicle.")


if __name__ == "__main__":
    main()
